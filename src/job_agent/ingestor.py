import csv
import hashlib
import json
import logging
from pathlib import Path
from typing import Iterable

import httpx

from .db import Database

logger = logging.getLogger(__name__)


def job_hash(title: str, company: str, url: str) -> str:
    return hashlib.sha256(f"{title.strip().lower()}|{company.strip().lower()}|{url.strip()}".encode()).hexdigest()


def normalise(job: dict, source: str) -> dict:
    title = str(job.get("title") or "Untitled").strip()
    company = str(job.get("company") or "Unknown").strip()
    url = str(job.get("url") or "").strip()
    if not url:
        return {}
    return {
        "title": title,
        "company": company,
        "location": str(job.get("location") or "").strip(),
        "url": url,
        "description": str(job.get("description") or ""),
        "source": source,
        "hash": job_hash(title, company, url),
    }


class ATSIngestor:
    def __init__(self, db: Database, timeout: float = 20.0):
        self.db = db
        self.timeout = timeout

    async def greenhouse(self, board: str) -> list[dict]:
        url = f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true"
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.get(url)
            response.raise_for_status()
            jobs = response.json().get("jobs", [])
        return [normalise({
            "title": j.get("title"), "company": board,
            "location": (j.get("location") or {}).get("name", "") if isinstance(j.get("location"), dict) else str(j.get("location") or ""),
            "url": j.get("absolute_url"), "description": j.get("content", "")
        }, "greenhouse") for j in jobs]

    async def lever(self, site: str) -> list[dict]:
        url = f"https://api.lever.co/v0/postings/{site}?mode=json"
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.get(url)
            response.raise_for_status()
            jobs = response.json()
        return [normalise({
            "title": j.get("text"), "company": (j.get("categories") or {}).get("team") or site,
            "location": (j.get("categories") or {}).get("location", ""),
            "url": j.get("hostedUrl") or j.get("applyUrl", ""),
            "description": j.get("descriptionPlain") or j.get("description", "")
        }, "lever") for j in jobs]

    async def ashby(self, organization: str) -> list[dict]:
        url = f"https://api.ashbyhq.com/posting-api/job-board/{organization}?includeCompensation=true"
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.get(url)
            response.raise_for_status()
            jobs = response.json().get("jobs", [])
        return [normalise({
            "title": j.get("title"), "company": organization,
            "location": j.get("location", ""),
            "url": j.get("jobUrl"), "description": j.get("descriptionPlain") or j.get("description", "")
        }, "ashby") for j in jobs]

    def scrapling_stub(self, url: str) -> list[dict]:
        """Placeholder for Scrapling/website-specific parsers.
        Install scrapling and implement selectors for InfoJobs/Tecnoempleo here.
        """
        logger.info("Scrapling stub skipped; no parser configured for %s", url)
        return []

    def save_jobs(self, jobs: Iterable[dict]) -> int:
        inserted = 0
        for job in jobs:
            if not job:
                continue
            try:
                if self.db.insert_job(job):
                    inserted += 1
            except Exception as exc:
                logger.exception("Failed to store job %s: %s", job.get("url"), exc)
        return inserted

    async def playwright_description(self, url: str) -> str:
        try:
            from playwright.async_api import async_playwright
            async with async_playwright() as playwright:
                browser = await playwright.chromium.launch(headless=True)
                page = await browser.new_page()
                await page.goto(url, wait_until="domcontentloaded", timeout=30000)
                text = await page.locator("body").inner_text(timeout=30000)
                await browser.close()
                return text[:30000]
        except Exception as exc:
            logger.warning("Playwright fallback failed for %s: %s", url, exc)
            return ""

    async def ingest_urls_csv(self, csv_path: str | Path) -> int:
        path = Path(csv_path)
        if not path.exists():
            logger.warning("Manual URLs file not found: %s", path)
            return 0
        inserted = 0
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle):
                url = (row.get("url") or "").strip()
                if not url:
                    continue
                description = (row.get("description") or "").strip()
                if not description:
                    description = await self.playwright_description(url)
                job = normalise({
                    "title": row.get("title") or "Manual opportunity",
                    "company": row.get("company") or "Unknown",
                    "location": row.get("location") or "",
                    "description": description,
                    "url": url,
                }, row.get("source") or "manual")
                if job:
                    try:
                        inserted += int(bool(self.db.insert_job(job)))
                    except Exception as exc:
                        logger.exception("Failed to store manual job %s: %s", url, exc)
        return inserted

    def ingest_company_watchlist(self, csv_path: str | Path) -> list[dict]:
        path = Path(csv_path)
        if not path.exists():
            return []
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            return [row for row in csv.DictReader(handle) if (row.get("slug") or "").strip()]

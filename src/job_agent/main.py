import argparse
import asyncio
import logging
import os
from pathlib import Path

from .db import Database
from .ingestor import ATSIngestor
from .notifier import html_digest, terminal_digest
from .scorer import JobScorer
from .tailor import DocumentTailor

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"), format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)


def split_watchlist(value: str | None) -> list[str]:
    return [item.strip() for item in (value or "").split(",") if item.strip()]


async def ingest(db: Database, urls_csv: str) -> int:
    ingestor = ATSIngestor(db)
    total = await ingestor.ingest_urls_csv(urls_csv)

    for board in split_watchlist(os.getenv("GREENHOUSE_BOARDS")):
        try:
            jobs = await ingestor.greenhouse(board)
            total += ingestor.save_jobs(jobs)
        except Exception as exc:
            logger.exception("Greenhouse watchlist failed for %s: %s", board, exc)

    for site in split_watchlist(os.getenv("LEVER_SITES")):
        try:
            jobs = await ingestor.lever(site)
            total += ingestor.save_jobs(jobs)
        except Exception as exc:
            logger.exception("Lever watchlist failed for %s: %s", site, exc)

    for organization in split_watchlist(os.getenv("ASHBY_ORGS")):
        try:
            jobs = await ingestor.ashby(organization)
            total += ingestor.save_jobs(jobs)
        except Exception as exc:
            logger.exception("Ashby watchlist failed for %s: %s", organization, exc)

    return total


def read_cv_text(cv_path: str) -> str:
    path = Path(cv_path)
    if not path.exists():
        return "CV profile not provided."
    if path.suffix.lower() == ".pdf":
        try:
            from pypdf import PdfReader
            return "\n\n".join(page.extract_text() or "" for page in PdfReader(str(path)).pages)
        except Exception as exc:
            logger.warning("Could not extract CV PDF %s: %s", path, exc)
            return "CV PDF could not be extracted."
    return path.read_text(encoding="utf-8")


def run_once(db_path: str, urls_csv: str, cv_path: str, output_dir: str,
             ollama_host: str, ollama_model: str) -> None:
    db = Database(db_path)
    with db.connect():
        pass

    inserted = asyncio.run(ingest(db, urls_csv))
    logger.info("Ingestion complete: %d new jobs", inserted)

    cv_text = read_cv_text(cv_path)
    scorer = JobScorer(ollama_host, ollama_model, cv_text)
    tailor = DocumentTailor(ollama_host, ollama_model, cv_text, output_dir)

    unscored = db.get_unscored_jobs()
    logger.info("Scoring %d unscored jobs", len(unscored))
    for row in unscored:
        job = dict(row)
        try:
            score, rationale = scorer.score(job)
            db.save_score(job["id"], score, rationale)
            if score > 7:
                path = tailor.tailor(job)
                db.save_document(job["id"], str(path))
                logger.info("High-score job tailored: %s at %s", job["title"], job["company"])
        except Exception as exc:
            logger.exception("Failed to process job %s: %s", job["id"], exc)

    rows = db.digest(hours=24, minimum_score=7)
    terminal_digest(rows)
    html_path = html_digest(rows, Path(output_dir) / "daily-digest.html")
    logger.info("Digest written to %s", html_path)


def cli() -> None:
    parser = argparse.ArgumentParser(description="Daily management job ingestion and scoring pipeline")
    parser.add_argument("--db", default=os.getenv("JOB_DB_PATH", "/data/jobs.db"))
    parser.add_argument("--urls", default=os.getenv("URLS_CSV_PATH", "/app/data/urls.csv"))
    parser.add_argument("--cv", default=os.getenv("PROFILE_PATH", "/app/data/Bruno_Cervantes_CV.pdf"))
    parser.add_argument("--output", default=os.getenv("OUTPUT_DIR", "/output"))
    parser.add_argument("--ollama-host", default=os.getenv("OLLAMA_HOST", "http://host.docker.internal:11434"))
    parser.add_argument("--ollama-model", default=os.getenv("OLLAMA_MODEL", "qwen2.5:14b"))
    args = parser.parse_args()
    run_once(args.db, args.urls, args.cv, args.output, args.ollama_host, args.ollama_model)

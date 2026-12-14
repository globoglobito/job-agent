import logging
from pathlib import Path

from ollama import Client

logger = logging.getLogger(__name__)


class DocumentTailor:
    def __init__(self, host: str, model: str, cv_text: str, output_dir: str | Path):
        self.client = Client(host=host)
        self.model = model
        self.cv_text = cv_text
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def tailor(self, job: dict) -> Path:
        safe_company = "".join(c if c.isalnum() else "-" for c in job["company"]).strip("-")
        safe_title = "".join(c if c.isalnum() else "-" for c in job["title"]).strip("-")
        path = self.output_dir / f"{safe_company}-{safe_title}-{job['id']}.md"

        prompt = f"""Tailor only the CV's "Profile" and "Selected Contributions" sections to this job.
Do not invent facts. Emphasize, only when relevant:
- management of an 18-person cross-regional team
- VP/CEO reporting
- €500k Databricks cost savings
- Madrid/Spain senior leadership context
Keep the result concise, credible, and ATS-friendly. Return Markdown for those two sections only.

JOB TITLE: {job['title']}
COMPANY: {job['company']}
LOCATION: {job.get('location', '')}
JOB DESCRIPTION:
{job.get('description', '')[:18000]}

CV:
{self.cv_text[:12000]}
"""
        try:
            response = self.client.chat(model=self.model, messages=[{"role": "user", "content": prompt}])
            content = response["message"]["content"]
        except Exception as exc:
            logger.warning("Ollama tailoring failed for job %s: %s", job["id"], exc)
            content = "## Profile\n\nSenior technology leader with cross-regional team, executive reporting, and platform transformation experience.\n\n## Selected Contributions\n\n- Led an 18-person cross-regional team and reported to VP/CEO stakeholders.\n- Delivered €500k Databricks cost savings."

        header = f"# Tailored CV — {job['title']} at {job['company']}\n\nSource: {job['url']}\n\n"
        path.write_text(header + content.strip() + "\n", encoding="utf-8")
        return path

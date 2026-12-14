import json
import logging
import re

from ollama import Client

logger = logging.getLogger(__name__)

HARD_REJECT_TERMS = (
    "quota", "sales", "business development", "account executive", "insurance",
    "consulting", "consultancy", "consultant", "banking", "financial services",
    "investment bank", "player-coach", "hands-on coding"
)

EXCLUDED_EMPLOYERS = (
    "telefónica", "telefonica", "indra", "ibm", "iberdrola", "airbus"
)


class JobScorer:
    def __init__(self, host: str, model: str, cv_text: str):
        self.client = Client(host=host)
        self.model = model
        self.cv_text = cv_text

    @staticmethod
    def title_matches(title: str) -> bool:
        normalized = title.lower()
        return any(term in normalized for term in (
            "head of", "director", "lead", "manager"
        )) and any(scope in normalized for scope in ("platform", "data", "ai", "artificial intelligence", "engineering", "technology"))

    @staticmethod
    def is_pure_product_manager(title: str) -> bool:
        normalized = re.sub(r"\s+", " ", title.lower()).strip()
        return "product manager" in normalized and not any(x in normalized for x in ("head", "director", "lead", "vp", "chief", "principal"))

    def deterministic_score(self, title: str, location: str, description: str, company: str = "") -> tuple[int, list[str]]:
        haystack = f"{title}\n{location}\n{description}\n{company}".lower()
        score = 0
        reasons = []

        if self.title_matches(title):
            score += 3
            reasons.append("Leadership title matches management scope (+3)")

        if any(term in haystack for term in (
            "team leadership", "budget ownership", "multi-region", "governance"
        )):
            score += 3
            matched = [term for term in ("team leadership", "budget ownership", "multi-region", "governance") if term in haystack]
            reasons.append("JD includes leadership scope: " + ", ".join(matched) + " (+3)")

        if "madrid" in location.lower() or "remote, spain" in haystack:
            score += 2
            reasons.append("Location is Madrid or explicitly Remote, Spain (+2)")

        reject = [term for term in HARD_REJECT_TERMS if term in haystack]
        for term in ("terraform", "python"):
            if re.search(rf"\b{term}\b", haystack) and re.search(r"hands.?on|required|required skills|must have", haystack):
                reject.append("hands-on coding/technical requirement")
                break

        if reject:
            score = -10
            reasons.append("Hard reject terms detected: " + ", ".join(dict.fromkeys(reject)) + " (-10)")

        if self.is_pure_product_manager(title):
            score = -10
            reasons.append("Pure Product Manager title without leadership scope (-10)")

        employer_reject = [employer for employer in EXCLUDED_EMPLOYERS if employer in haystack]
        if employer_reject:
            score = -10
            reasons.append("Excluded employer detected: " + ", ".join(dict.fromkeys(employer_reject)) + " (-10)")

        return max(-10, min(10, score)), reasons

    def score(self, job: dict) -> tuple[int, str]:
        title = job.get("title", "")
        location = job.get("location", "")
        description = job.get("description", "")
        employer = job.get("employer", "")
        score, reasons = self.deterministic_score(title, location, description, job.get("company", ""))

        llm_reasoning = ""
        prompt = f"""You assess job suitability. Return strict JSON only with keys "rationale" and "decision_notes".
Do not change the score. Use these facts:
- Deterministic score: {score}
- Detected reasons: {json.dumps(reasons)}

CV:
{self.cv_text[:12000]}

JOB:
Title: {title}
Location: {location}
Description:
{description[:18000]}

Explain briefly whether the role fits an ambitious senior technology leader in Spain (Madrid/Remote), and mention any notable mismatch. Keep output factual and concise."""
        try:
            response = self.client.chat(model=self.model, messages=[{"role": "user", "content": prompt}], format="json")
            content = response["message"]["content"]
            parsed = json.loads(content)
            llm_reasoning = str(parsed.get("rationale") or content)
        except Exception as exc:
            logger.warning("Ollama scoring failed: %s", exc)
            llm_reasoning = "LLM unavailable; score based on deterministic rules."

        rationale = " | ".join(reasons)
        if llm_reasoning:
            rationale += " | " + llm_reasoning
        return score, rationale[:4000]

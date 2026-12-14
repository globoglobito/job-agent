from html import escape
from pathlib import Path


def terminal_digest(rows) -> None:
    if not rows:
        print("No high-scoring jobs found in the last 24 hours.")
        return
    for row in rows:
        print(f"[{row['score']}/10] {row['title']} — {row['company']} ({row['location'] or 'Location unspecified'})")
        print(f"  Rationale: {row['rationale']}")
        print(f"  CV: {row['markdown_path'] or 'Not tailored'}")
        print(f"  Link: {row['url']}")


def html_digest(rows, path: str | Path) -> Path:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    cards = []
    for row in rows:
        cv_link = f'<a href="file:///{escape(str(row["markdown_path"] or ""), quote=True)}">Tailored CV</a>' if row["markdown_path"] else "No tailored CV"
        cards.append(f"""
        <article><h2>{escape(row['title'])} — {escape(row['company'])}</h2>
        <p><strong>Score:</strong> {row['score']}/10</p>
        <p><strong>Location:</strong> {escape(row['location'] or 'Not specified')}</p>
        <p>{escape(row['rationale'])}</p>
        <p><a href="{escape(row['url'], quote=True)}">Job listing</a> | {cv_link}</p></article>
        """)
    html = "<!doctype html><html><head><meta charset='utf-8'><title>Job-Agent Daily Digest</title></head><body><h1>Daily Job Digest</h1>" + "".join(cards or ["<p>No high-scoring jobs found.</p>"]) + "</body></html>"
    output.write_text(html, encoding="utf-8")
    return output

# Job Agent

A local-first Python batch pipeline that ingests senior management job listings, scores them for Madrid/Remote Spain roles, tailors CV sections for scores above 7, and produces a daily terminal/HTML digest. It does not apply to jobs.

## Project layout

- `src/job_agent/` — ingestion, SQLite, scoring, tailoring, notifications, and CLI
- `data/profile.md` — source CV/profile facts; replace with your real CV profile
- `data/urls.csv` — manual job URL drops
- `k8s/` — PVC and CronJob manifests
- `Dockerfile` — Linux/Python/Playwright container
- `output/` — tailored Markdown and HTML digest

## Requirements

- Windows with WSL2
- Python 3.11+
- Ollama on the Windows/host side
- An existing Kubernetes cluster
- Docker or a Kubernetes-compatible container builder

## Start Ollama and pull a model

```powershell
ollama pull qwen2.5:14b
# or
ollama pull llama3.1:8b
ollama serve
```

Verify the API:

```powershell
Invoke-RestMethod http://localhost:11434/api/tags
```

To let Ollama accept traffic from containers, keep Ollama listening on `0.0.0.0:11434` (Windows Ollama exposes this endpoint by default). Do not expose it to untrusted networks.

## Local setup

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m playwright install chromium

$env:OLLAMA_HOST="http://host.docker.internal:11434"
$env:OLLAMA_MODEL="qwen2.5:14b"
$env:JOB_DB_PATH=".\data\jobs.db"
$env:OUTPUT_DIR=".\output"
python -m job_agent
```

Set `PYTHONPATH=src` in PowerShell if needed for an IDE run configuration.

## Manual URLs

Edit `data/urls.csv` using `title,company,location,url,source,description` columns. The `description` field is optional. ATS watchlists can be set locally with:

```powershell
$env:GREENHOUSE_BOARDS="acme,example"
$env:LEVER_SITES="acme,example"
$env:ASHBY_ORGS="acme,example"
```

Greenhouse, Lever, and Ashby API ingestion is implemented. Scrapling and Playwright hooks are deliberately isolated for per-site parser implementations. The Scrapling implementation stub is in `src/job_agent/ingestor.py`; add site selectors only for InfoJobs/Tecnoempleo and retain error isolation.

## Company watchlist and culture review

Edit `data/company-watchlist.csv` to control targets. It includes Databricks, Grafana Labs, Elastic, MongoDB, Confluent, GitLab, and other remote-friendly technology companies. The excluded companies—Telefónica, Indra, IBM, Iberdrola, and Airbus—are intentionally omitted.

The `culture_review` column is a manual review checkpoint, not an automated verdict. Before applying, review current employee comments on Glassdoor and ideally several former and current employees. A role is not approved solely because the company has awards or a good average rating.

## Kubernetes

Find the WSL2 gateway and update `hostAliases.ip` in `k8s/cronjob.yaml` if `172.17.0.1` is not reachable:

```bash
ip route show default
```

Create a watchlist secret only if needed:

```bash
kubectl create secret generic job-agent-watchlists \
  --from-literal=GREENHOUSE_BOARDS='acme,example' \
  --from-literal=LEVER_SITES='acme,example' \
  --from-literal=ASHBY_ORGS='acme,example'
```

Build and load the image into the cluster (adapt this command for your registry/runtime):

```bash
docker build -t job-agent:latest .
kubectl apply -f k8s/pvc.yaml
kubectl apply -f k8s/cronjob.yaml
```

The CronJob runs at 08:00 Europe/Madrid. For Docker Desktop Kubernetes, `host.docker.internal` may already resolve. For WSL/minikube/k3s, use the WSL host gateway IP discovered above.

## Scoring

The pipeline applies deterministic scoring: title +3, leadership scope +3, Madrid/Remote Spain +2, hard rejects -10, and pure Product Manager titles without leadership -10. Ollama is used to explain and qualify the result, not to silently alter the deterministic score.

## Output

- SQLite database: `/data/jobs.db`
- Tailored Markdown: `/output/*.md`
- HTML digest: `/output/daily-digest.html`

## CV and exclusions

Place the CV PDF at `data/Bruno_Cervantes_CV.pdf`. The pipeline extracts PDF text directly. Replace it with a revised CV and push/rebuild the image as needed. Industries hard-rejected by the pipeline are insurance, banking, and consultancy/consulting roles.

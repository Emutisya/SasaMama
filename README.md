# SasaMama

A maternal-health information and care-navigation prototype for Kenya: source-linked answers, urgent-care guidance, nearby facility suggestions and feedback, with English and limited Swahili support.

**Live demo:** https://sasamama-web.vercel.app

## Run the web app

Use Python 3.12 or later. These commands are for PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

**The API key is intentionally omitted from this repository.** Open `.env` and add your own `OPENAI_API_KEY` for testing or reproduction. Keep the existing model setting, or choose a model available to your account that supports structured responses. Never commit your filled `.env` file. Live requests incur provider charges and are subject to the provider's data policies; use synthetic questions.

```powershell
.\.venv\Scripts\python.exe demo.py
```

Open http://127.0.0.1:8000. The source library, prepared retrieval model and facility snapshot are included, so no separate database or model-preparation step is needed.

## Notebook and evaluation

`demo.ipynb` is the complete, standalone notebook submission, including the knowledge base, application, frozen baseline, 47 synthetic cases, before-and-after charts, metric rationale and scoring rubric. Saved outputs can be read without setup. To rerun it:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-notebook.txt
.\.venv\Scripts\python.exe -m jupyterlab demo.ipynb
```

Run all cells. The initial MiniLM download requires internet. Default execution makes no OpenAI calls; follow the notebook's masked-key instructions to enable `RUN_LIVE` or launch its full web interface with `LAUNCH_WEB_APP`.

Emergency recall improved from 21/22 to 22/22, false urgent alerts fell from 11/25 to 1/25, and the rubric improved from 4/8 to 8/8. These are developer-labelled synthetic results, not clinical validation; one Swahili educational question still over-escalates.

## Files and maintenance

The root Python files contain the app, retrieval, safeguards, personalisation and care lookup. `public` is the only web-frontend copy; `api` and `vercel.json` support hosting. `data` contains the source and facility snapshots with provenance, and `models` contains the matching MiniLM assets and licence. `tests` contains focused engineering checks:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -q
```

The ingestion scripts refresh the approved public datasets. After reviewing any knowledge-base changes, use the notebook dependencies and run `python prepare_deployment.py` to rebuild matching retrieval assets. The standalone notebook is a frozen evaluation snapshot and must be deliberately rebuilt for a new evaluated version.

For Vercel, configure `OPENAI_API_KEY`, `OPENAI_MODEL` and a private 32-byte hexadecimal `SESSION_SECRET` in the project environment variables, not in GitHub.

**Limits:** Education and care navigation only, not diagnosis, prescriptions, a staffed helpdesk or ambulance dispatch. Facility services are unverified and must be confirmed directly. Source links, dataset attribution, model licensing and medical safety notices are retained.

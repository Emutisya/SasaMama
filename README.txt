SASAMAMA
Source-linked maternal-health information prototype. Not clinically validated.

LIVE APP
https://sasamama-web.vercel.app

PROJECT LAYOUT
The root folder is the lightweight Vercel web runtime. Its MiniLM ONNX encoder
uses the same model and prepared source vectors as the notebook implementation.
It includes the improved context-aware emergency rules in demo.py and safety.py.
No model was retrained and no emergency dispatch integration exists.

assessment\demo.ipynb is the complete, executed assessment notebook.
assessment\reflection_memo.pdf is the two-page reflection and before/after figure.
assessment\evaluation_results contains raw cases, metrics and the PNG chart.
assessment\data\evaluation_baseline preserves the original code, frozen cases,
rubric, hashes and public-source vectors for reproducing the improvement cycle.
The root demo.ipynb is the standalone submission: it bundles the full app,
knowledge base and reproducible evaluation, without external project folders.
SasaMama_Submission.zip contains only that notebook; no reflection memo or key
is included in the submission. The assessment folder is the development archive.
The assessment folder is excluded from Vercel uploads and function bundles.

REPRODUCE THE ASSESSMENT
Open PowerShell in assessment, create a Python environment, then run:
  python -m pip install -r requirements.txt
  python -m jupyterlab demo.ipynb
  python -B evaluation.py
The default evaluation is synthetic, runs routing and local retrieval, and makes
no LLM/API calls. It is not a clinical trial or a test of generated-answer quality.
The rubric improved from 4/8 to 8/8 on 47 frozen cases, not to perfect coverage.
One Swahili educational question still produces an unnecessary urgent alert.

HOSTING AND SECRETS
Production dependencies are in requirements.txt; prepared model assets and their
license are in models. Public frontend files are in public. The Vercel adapter
is api\index.py. OPENAI_API_KEY and SESSION_SECRET belong only in private Vercel
environment variables; OPENAI_MODEL selects an account-supported model.
No .env, private runtime state or credentials are committed. Sessions use bounded,
encrypted, expiring tab-local tokens. No patient database or staffed handoff exists.
Use the Vercel CLI from this folder to deploy; deleting local source does not
remove a deployment already running on Vercel. Preserve its environment variables.

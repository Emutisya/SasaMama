SASA MAMA
Conversational maternal-health information assistant. Not a clinical service.

PRIMARY FILES
demo.ipynb: source inventory, prompts, examples, executed before/after evaluation,
            charts, rubric, metric rationale and reflection memo.
reflection_memo.pdf: separate two-page assessment reflection, including the chart.
demo.py:    web chatbot entry point using the same functions.
demo.html:  custom, responsive chat interface.

THREE FEATURES
Evidence-linked maternal/newborn information; urgent-care guidance with explicitly
simulated callback tickets; ratings and content-free session metrics.
English and selected Swahili phrases only. No Thiomi model is installed.

QUICK START ON THIS COMPUTER
The previous project's environment can run this clean copy without copying
its old notebooks, credentials, downloaded PDFs or caches:

  Set-Location 'C:\Users\emutisya\Documents\SasaMama'
  & 'C:\Users\emutisya\sasamama\.venv\Scripts\python.exe' -B demo.py

Open http://127.0.0.1:8000. Stop with Ctrl+C. Optional: --port 8001.
The previous Streamlit launch command still embeds the custom chat interface.
For the notebook, use the same interpreter with -m jupyterlab demo.ipynb.
The existing Python (sasamama) notebook kernel supplies the dependencies.

INDEPENDENT SETUP / ANOTHER COMPUTER
Open PowerShell in this folder:
  python -m venv .venv
  .\.venv\Scripts\python.exe -m pip install -r requirements.txt
  .\.venv\Scripts\python.exe -m ipykernel install --prefix .venv --name sasamama --display-name "Python (sasamama)"
  .\.venv\Scripts\python.exe -B demo.py
  .\.venv\Scripts\python.exe -m jupyterlab demo.ipynb

LIVE LLM
The web chat always uses live, evidence-grounded LLM answers; no toggle is needed.
Initial embedding-model use may need internet. Recognised urgent messages bypass
retrieval and model calls, including selected misspellings of danger-sign words.
The notebook can separately demonstrate retrieval-only source summaries.
The native server warms the guidance library at startup. Public-source embeddings
are cached in .cache and automatically rebuilt when source text or model settings
change. Existing model files are loaded locally without a network version check.
The chat shows the real retrieval/writing/checking phase while waiting. Model
generation has no automatic retry; temporary failures return a safe fallback.

For live generation, create a local .env file containing OPENAI_API_KEY and,
optionally, OPENAI_MODEL. Use a replacement key configured directly on your
computer, never in chat or submission files. Account billing and model access
are required. The configured default is gpt-6.1-terra; use a model your account
supports. Environment variables take precedence over .env.

Questions are free-form, not selected from scenarios. The source library covers
planning pregnancy, antenatal care, birth, recovery, feeding and newborn care.
OpenAI receives the question, up to six recent answered turns, optional pregnancy
stage/mode and evidence. Avoid identifying details. Provider retention still
applies. Use synthetic inputs for assessment and validation. The saved notebook
keeps provider calls disabled so default execution does not incur API charges.
For contextual follow-ups, an additional small model call resolves
references into a standalone search question. It does not produce health advice;
if rewriting fails, retrieval still tries the original/contextual question.

KNOWLEDGE LIBRARY
The original curated Kenyan/WHO/UNICEF summaries are supplemented by downloaded
NHS patient-education sections. data\source_manifest.json records the snapshot,
canonical source URLs, download failures and a content hash. Each section retains
its complete text for generation; smaller embedding windows point back to it so
caveats are not lost just because an embedding window ends. Hybrid retrieval
combines local semantic vectors and BM25 keyword ranks; this is not medical
confidence. Replies use only retrieved evidence and verified source identifiers.
UK service pathways, schedules and phone numbers must not be used as Kenyan policy.
Automated extraction is NOT clinical review. Stage/topic labels are coarse
navigation aids, not an individual risk assessment. Unknown weeks/review dates
remain unknown. Tables, diagrams and videos are not interpreted. Source sections
need clinician review before clinical deployment. The library is broad, not
exhaustive; linked pages do not automatically make every possible answer known.
Refresh the bounded approved library with:
  .\.venv\Scripts\python.exe -B ingest_sources.py
Inspect the manifest and source changes before deploying an updated snapshot.

SHARED SUPPORT FILES
engine.py and safety.py: retrieval, provider calls, input and output safeguards.
web_server.py: loopback HTTP adapter, bounded sessions and model concurrency.
demo.html, theme.css and assets: interface and supplied-reference artwork.
data\passages.json and data\demo_passages.json: selected source-linked summaries.
data\source_library.json: extracted complete sections with clinical-review status.
data\source_manifest.json and data\source_notes.txt: provenance and limitations.
tests: focused engineering checks, not clinical validation.
Keep these files with the two primary files when sharing the project.

BOUNDARIES
Facility cards rank partial map listings by distance, not verified clinical suitability.
922 is a tap-to-call option supported by the linked Amref report, not a dispatch
API. No automatic call, ambulance, real callback or monitored helpdesk exists.
Callback tickets need per-request consent and are SIMULATED only. Nobody calls.
The emergency care card keeps Call 922 visible, offers optional GPS sharing or
manual area entry, and shows up to three nearby hospital map listings. Long source
references are collapsed. Registry and callback controls are not shown. Simulated
callback logic remains available for notebook demonstrations, not a live handoff.
No SMS/WhatsApp integration, outbound reminders or scheduler is implemented.
Rules can miss emergencies or over-escalate. Source IDs do not prove accuracy.

NEARBY CARE
care.py ranks public hospital listings locally using straight-line distance.
data\facilities.json contains 1,081 hospital-tagged Kenya Healthsites/OSM records
from the HDX resource updated 29 September 2026. A partial map directory does not
establish maternity/emergency capability, staffing, bed availability or opening
status. Obvious non-maternal, closed/proposed and clinic listings are excluded;
this filter is not clinical verification. Every card says services need confirmation.
Only the selected public hospital records are checked against the OSM API for
contact details; public record responses may be cached for an hour. Missing phone
numbers are not invented. Polygon positions use approximate bounding-box centres.
GPS coordinates are used transiently on this server, not sent to OpenAI or the
map-detail API and not added to conversations, profiles, events or disk. Manual
town searches are sent to Nominatim with clear user consent, limited to Kenya and
rate-limited. Ambiguous areas require a selection. Provider retention is separate.
Directions open Google Maps with the hospital destination, not a supplied origin.
No search should delay urgent care. The 922 button works independently of lookup.
Refresh the public snapshot and restart the app with:
  .\.venv\Scripts\python.exe -B ingest_facilities.py
Attribution: OpenStreetMap contributors / Kenya Healthsites via HDX.
Source: https://data.humdata.org/dataset/kenya-healthsites
ODbL: https://opendatacommons.org/licenses/odbl/1-0/
https://www.openstreetmap.org/copyright

PRIVACY
No credentials or real user records are bundled. Avoid identifying health details.
Up to six exchanges and 100 content-free event records stay in server session
memory, associated with a random HttpOnly, SameSite cookie. The session expires
after one hour without a request; expired records are removed on a later request.
New chat immediately clears that session's conversation, profile, events and
simulated queue from application memory. Provider retention is separate.
Closing a tab does not guarantee immediate server deletion.
No production analytics collector or patient-record database exists.
Provider and hosting retention are separate. Do not submit .env or .venv.

DEPLOYMENT STATUS
Production-like conversation is not production clinical readiness. The server
binds to loopback only; do not expose this development adapter to the internet.
A real deployment still needs clinician and native-speaker review, Kenyan policy
and emergency-service verification, representative safety/grounding evaluation,
approved hosting with TLS and access controls, privacy/retention operations and
a staffed handoff integration. No such approval or integration is claimed here.

EVALUATION
  .\.venv\Scripts\python.exe -m unittest discover -s tests -q
  .\.venv\Scripts\python.exe -B evaluation.py
The notebook contains one completed context-aware emergency-routing improvement
cycle. The original source, 47 synthetic cases, rubric and input hashes were
frozen in data\evaluation_baseline before editing the guardrails. Its bundled
public-source embeddings can restore the cache on another computer. The same
cases run against saved baseline and improved code, with real local retrieval
and no provider calls. Do not overwrite the baseline after tuning.
Full case-level evidence: evaluation_results\before_after.json.
Chart: evaluation_results\before_after.png, also embedded in the notebook and memo.
The rubric is descriptive; any missed expected emergency fails the synthetic gate.
One Swahili definition question remains over-escalated and stays in the results.
Synthetic routing checks are not clinical or translation validation, and this
cycle does not measure generated-answer accuracy or real care outcomes.

HOSTED COPY AND BACKUP
The SasaMama-Vercel copy uses the same improved guardrails. Its private source
backup is https://github.com/Emutisya/SasaMama. The assessment folder in that
repository contains the notebook, full reproducible evaluation and reflection
memo, separate from the lightweight hosted runtime. The frozen pre-change code
remains in data\evaluation_baseline so the comparison can be rerun.
The local submission archive is sasa_mama_submission.zip. Credentials and
private runtime files are excluded from both the archive and GitHub.

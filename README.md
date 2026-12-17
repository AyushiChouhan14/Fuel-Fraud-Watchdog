# Fuel-Fraud Watchdog

FastAPI service that compares each fuel card swipe to truck GPS, computes **deterministic** risk and fraud flags, optionally enriches explanations with **Ollama**, and stores historical benign swipe patterns in **Chroma** for context only (scoring is unchanged).

## Requirements

- Python 3.11+ (3.14 works with the current stack)
- Optional: [Ollama](https://ollama.com) for LLM-generated `reason` text
- Optional: [n8n](https://n8n.io) for automation (`workflows/`)

## Setup

```bash
cd "Fuel-Fraud Watchdog"
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Create a `.env` file in the project root (see [Environment](#environment)). The app loads it via `pydantic-settings`.

## Run

From the project root (so `.env` is found):

```bash
source .venv/bin/activate
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000 --app-dir .
```

- API docs: http://127.0.0.1:8000/docs  
- Health: `GET /health`

### Streamlit UI (optional)

With the API running, in another terminal from the project root:

```bash
streamlit run streamlit/dashboard.py
```

Opens a browser UI: enter **truck ID** only; preset swipe coordinates and card fields are sent to `POST /webhook/fuel-swipe` (default base URL `http://127.0.0.1:8000`, configurable in the sidebar).

## Environment

| Variable | Default | Description |
|----------|---------|-------------|
| `FRAUD_RISK_THRESHOLD` | `0.8` | Score above this ⇒ `fraud: true` |
| `DISTANCE_RISK_FULL_KM` | `25.0` | Exponential distance scale (km) |
| `ROUTE_DEVIATION_FULL_KM` | `30.0` | Route deviation scale (km) |
| `ROUTE_DEVIATION_WEIGHT` | `0.35` | Blend weight when route deviation is set |
| `USE_OLLAMA` | `false` | Set `true` to call Ollama for `reason` |
| `OLLAMA_BASE_URL` | `http://127.0.0.1:11434` | Ollama HTTP API |
| `OLLAMA_MODEL` | `mistral` | Model tag (e.g. `llama3.2:3b`) |
| `VECTOR_STORE_ENABLED` | `true` | Set `false` to skip Chroma |
| `CHROMA_PERSIST_DIR` | `data/chroma` | On-disk Chroma data |
| `VECTOR_STORE_AUTO_INGEST_BENIGN` | `false` | If `true`, ingests LOW non-fraud swipes automatically |
| `N8N_ALERT_WEBHOOK_URL` | _(empty)_ | **Streamlit only:** production n8n webhook URL for fleet email alerts |

Example `.env`:

```env
USE_OLLAMA=true
OLLAMA_MODEL=llama3.2:3b
OLLAMA_BASE_URL=http://127.0.0.1:11434
```

## API

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/health` | Liveness |
| `POST` | `/webhook/fuel-swipe` | Main swipe assessment (`FuelSwipeEvent` JSON) |
| `POST` | `/demo/swipe-30mi-off-route` | Demo: far swipe for mock truck `TRK-DEMO-FAR` |
| `POST` | `/admin/ingest-good-swipe` | Append a benign swipe to the vector store |

Response includes `request_id`, `risk_score`, `risk_level`, `fraud`, `confidence`, `anomaly_type`, optional `historical_good_neighbors` / `historical_context`, and `reason`.

## Design notes

- **Risk and fraud** come from `app/risk.py` and `app/geo.py` only.
- **Ollama** (`app/llm.py`) generates the short `reason`; if disabled or on error, a deterministic fallback is used.
- **Chroma** (`app/vector_store.py`) holds historical benign patterns for semantic context; it does **not** change `risk_score`.

First Chroma use may download a default embedding model (one-time, needs network).

## Demo script

```bash
chmod +x scripts/demo_off_route.sh
BASE_URL=http://127.0.0.1:8000 ./scripts/demo_off_route.sh
```

## n8n

Import `workflows/n8n-fuel-fraud-watchdog.json`. Point HTTP nodes at your API base URL (e.g. `http://127.0.0.1:8000` on the host, or `http://host.docker.internal:8000` if n8n runs in Docker).

### Streamlit → n8n fleet email (optional)

1. Import `workflows/n8n-streamlit-fleet-alert.json` in n8n.
2. Open **Email fleet manager**, set **From** / **To** and attach your **SMTP** credential.
3. **Activate** the workflow and copy the **production webhook URL** from **Streamlit alert webhook** (path `streamlit-fleet-alert`).
4. In Streamlit’s sidebar, paste that URL, or set env `N8N_ALERT_WEBHOOK_URL` before `streamlit run streamlit/dashboard.py`.
5. After a **fraud** or **HIGH** risk result, enable the checkbox and click **Send alert via n8n** — n8n receives the full assessment JSON and sends the email.

The FastAPI backend is unchanged; only Streamlit calls n8n over HTTP.

## Project layout

```
app/
  main.py          # Routes and orchestration
  geo.py           # Haversine distance
  risk.py          # Risk, confidence, anomaly type
  llm.py           # Ollama + fallback reason
  vector_store.py  # Chroma
  tms.py           # Mock truck positions (replace for production)
  schemas.py
  config.py
workflows/
  n8n-fuel-fraud-watchdog.json
  n8n-streamlit-fleet-alert.json   # Webhook → email for Streamlit “Send via n8n”
streamlit/
  dashboard.py # Streamlit UI (run: streamlit run streamlit/dashboard.py)
scripts/
```

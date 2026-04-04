# Voice2Vault

A personal BYOK (Bring Your Own Key) web app that transcribes university lectures into structured Obsidian study notes.

Upload an audio file, select the subject and unit, and Voice2Vault transcribes it locally with Whisper (or via Gemini ASR), then sends the transcript to an LLM of your choice to generate clean, hierarchical study notes saved directly to your vault.

---

## Features

- **Dual output** — verbatim transcription + structured study notes (Obsidian Markdown)
- **Local ASR** — faster-whisper runs fully offline; no audio leaves your machine
- **BYOK LLM** — aisuite supports OpenAI, Anthropic, Vertex AI (Gemini), Ollama, and others
- **Obsidian-native** — YAML frontmatter, wikilinks, callout blocks, auto-updated index files
- **Subject/Unit taxonomy** — organize notes by subject and unit; vault folders are derived from slugs
- **PDF slides context** — optionally attach course slides; the LLM links lecture content to your slides
- **Job history** — browse past transcriptions with status tracking and per-job note viewer
- **Web UI** — FastAPI + HTMX + Jinja2; no JavaScript framework, no build step

---

## Stack

| Layer | Technology |
|---|---|
| Web framework | FastAPI + Jinja2 + HTMX |
| ASR (local) | faster-whisper |
| ASR (cloud) | Google Gemini Audio |
| LLM | aisuite (`provider:model` format) |
| Database | SQLite via aiosqlite (no ORM) |
| PDF extraction | PyMuPDF |
| Audio chunking | ffmpeg (system dependency) |

> **Why aisuite and not LiteLLM?** LiteLLM suffered a supply-chain attack in March 2026 (v1.82.7–v1.82.8). aisuite is a lightweight, auditable alternative with the same `provider:model` API.

---

## Setup

### Prerequisites

- Python 3.10+
- ffmpeg installed system-wide

```bash
# Ubuntu/Debian
sudo apt-get install ffmpeg

# macOS
brew install ffmpeg
```

### Install

```bash
git clone https://github.com/youruser/voice2vault
cd voice2vault
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### Configure

```bash
cp .env.example .env
```

Edit `.env` — at minimum set your vault path:

```env
V2V_OBSIDIAN_VAULT_PATH=/absolute/path/to/your/ObsidianVault
```

### Run

```bash
venv/bin/uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000`.

---

## Environment Variables

All variables use the `V2V_` prefix.

| Variable | Default | Description |
|---|---|---|
| `V2V_OBSIDIAN_VAULT_PATH` | — | **Required.** Absolute path to your vault |
| `V2V_ASR_PROVIDER` | `whisper` | `whisper` or `gemini` |
| `V2V_WHISPER_MODEL_SIZE` | `base` | `tiny` / `base` / `small` / `medium` / `large-v3` |
| `V2V_LLM_MODEL` | `openai:gpt-4o-mini` | aisuite model string: `provider:model` |
| `V2V_LANGUAGE` | `es` | Note output language: `es` or `en` |
| `V2V_OPENAI_API_KEY` | — | OpenAI API key |
| `V2V_ANTHROPIC_API_KEY` | — | Anthropic API key |
| `V2V_GOOGLE_API_KEY` | — | Google API key (Gemini ASR only) |
| `V2V_GOOGLE_PROJECT_ID` | — | GCP project ID (Vertex AI LLM) |
| `V2V_GOOGLE_REGION` | `us-central1` | GCP region (Vertex AI LLM) |
| `V2V_GOOGLE_APPLICATION_CREDENTIALS` | — | Path to service account JSON (Vertex AI LLM) |
| `V2V_MAX_UPLOAD_SIZE_MB` | `500` | Max audio upload size |
| `V2V_DB_PATH` | `voice2vault.db` | SQLite database path |

### LLM model examples

```
openai:gpt-4o-mini
openai:gpt-4o
anthropic:claude-haiku-4-5-20251001
anthropic:claude-sonnet-4-20250514
google:gemini-2.5-flash          # requires Vertex AI credentials
ollama:llama3
```

### Using Google Gemini via Vertex AI

The `google:` provider in aisuite uses **Vertex AI**, not the Gemini API key. You need:

1. A GCP project with the Vertex AI API enabled
2. A service account with the **Vertex AI User** role
3. A downloaded JSON key for that service account

Set in Settings (or `.env`):
```env
V2V_GOOGLE_PROJECT_ID=my-gcp-project
V2V_GOOGLE_REGION=us-central1
V2V_GOOGLE_APPLICATION_CREDENTIALS=/path/to/service-account.json
```

---

## Vault Structure

Notes are saved to:
```
{vault}/{subject-slug}/{unit-number}/{class-type}-{class-number}/
    notes.md       # structured study notes
    verbatim.md    # word-for-word transcription
```

The subject index at `{vault}/{subject-slug}/index.md` is updated automatically after each successful transcription.

---

## Project Structure

```
app/
├── main.py                  # App factory, lifespan, router mounting
├── config.py                # Pydantic Settings (V2V_ env prefix)
├── models.py                # Pydantic schemas, enums (ClassType, JobStatus)
├── asr/
│   ├── base.py              # ASRProvider protocol
│   ├── whisper_provider.py  # faster-whisper (local)
│   └── gemini_provider.py   # Google Gemini Audio (cloud)
├── llm/
│   ├── provider.py          # aisuite wrapper
│   └── prompts/             # System prompt templates (.txt)
├── ingest/
│   ├── audio_processor.py   # ffmpeg chunking for large files
│   ├── file_handler.py      # Upload validation and temp storage
│   └── pdf_handler.py       # PyMuPDF slide text extraction
├── output/
│   ├── markdown_formatter.py # YAML frontmatter + Obsidian formatting
│   ├── router.py            # Decides output paths from taxonomy
│   └── index_manager.py     # Updates subject index files
├── db/
│   ├── database.py          # aiosqlite connection + schema init
│   └── repository.py        # CRUD for subjects, units, jobs
├── routes/
│   ├── transcribe.py        # Upload, status, taxonomy API
│   ├── history.py           # History page + lecture viewer
│   └── config_routes.py     # Settings page, subjects/units HTMX partials
├── tasks/
│   └── transcription_job.py # Background job: ASR → LLM → save
├── templates/               # Jinja2 HTML templates
└── static/css/app.css       # "Warm Archive" design system
```

---

## License

MIT

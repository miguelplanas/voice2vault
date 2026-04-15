# Voice2Vault

A personal BYOK (Bring Your Own Key) web app that transcribes university lectures into structured Obsidian study notes.

Upload an audio file, select the subject and unit, and Voice2Vault transcribes it locally with Whisper or via Google ASR, then sends the transcript to a configured LLM backend to generate clean, hierarchical study notes saved directly to your vault.

---

## Features

- **Dual output** — verbatim transcription + structured study notes (Obsidian Markdown)
- **Local ASR** — faster-whisper runs fully offline; no audio leaves your machine
- **BYOK LLM** — built-in `provider:model` wrapper for Google, Groq, Ollama, LM Studio, and vLLM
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
| LLM | Built-in multi-provider wrapper (`provider:model` format) |
| Database | SQLite via aiosqlite (no ORM) |
| PDF extraction | PyMuPDF |
| Audio chunking | ffmpeg (system dependency) |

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
| `V2V_OBSIDIAN_VAULT_PATH` | `/absolute/path/to/your/ObsidianVault` | **Required.** Absolute path to your vault |
| `V2V_ASR_PROVIDER` | `whisper` | Speech-to-text provider |
| `V2V_WHISPER_MODEL_SIZE` | `base` | Whisper model size |
| `V2V_WHISPER_DEVICE` | `cpu` | Whisper execution device |
| `V2V_WHISPER_COMPUTE_TYPE` | `int8` | Whisper compute precision |
| `V2V_GEMINI_ASR_MODEL` | `gemini-3-flash-preview` | Gemini ASR model |
| `V2V_CLOUD_STT_MODEL` | `chirp_3` | Google Cloud STT model |
| `V2V_LLM_MODEL` | `google:gemini-3-flash-preview` | `provider:model` string for supported LLM backends |
| `V2V_LLM_MAX_TOKENS` | `8192` | Maximum output tokens for the notes LLM |
| `V2V_LLM_TEMPERATURE` | `0.3` | Sampling temperature for the notes LLM |
| `V2V_LANGUAGE` | `es` | Note output language |
| `V2V_CHUNK_DURATION` | `1800` | Seconds per ASR chunk |
| `V2V_CHUNK_OVERLAP` | `10` | Overlap between ASR chunks in seconds |
| `V2V_MAX_UPLOAD_SIZE_MB` | `500` | Max audio upload size in MB |
| `V2V_HOST` | `127.0.0.1` | Server bind host |
| `V2V_PORT` | `8000` | Server bind port |
| `V2V_DEBUG` | `false` | Enable debug logging |
| `V2V_DB_PATH` | `voice2vault.db` | SQLite database path |
| `V2V_GOOGLE_API_KEY` | — | Google API key (Gemini ASR, optional Google AI Studio LLM) |
| `V2V_GOOGLE_BACKEND` | `aistudio` | Google LLM backend |
| `V2V_GOOGLE_PROJECT` | — | GCP project ID (required for vertex or cloud_stt) |
| `V2V_GOOGLE_LOCATION` | `us` | GCP location/region |
| `V2V_GOOGLE_SERVICE_ACCOUNT_JSON` | — | Path to service account JSON |
| `V2V_GROQ_API_KEY` | — | Groq API key |

### LLM model examples

```
google:gemini-3-flash-preview
google:gemini-2.5-flash
google:gemini-3.1-pro-preview
groq:llama-3.3-70b-versatile
ollama:llama3
lmstudio:local-model
vllm:qwen
```

### Using Google Gemini via Vertex AI

The `google:` provider can use **AI Studio** or **Vertex AI**, depending on `V2V_GOOGLE_BACKEND`.
For Vertex AI you need:

1. A GCP project with the Vertex AI API enabled
2. A service account with the **Vertex AI User** role
3. A downloaded JSON key for that service account

Set in Settings (or `.env`):
```env
V2V_GOOGLE_BACKEND=vertex
V2V_GOOGLE_PROJECT=my-gcp-project
V2V_GOOGLE_LOCATION=us
V2V_GOOGLE_SERVICE_ACCOUNT_JSON=/path/to/service-account.json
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
│   ├── provider.py          # multi-provider wrapper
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

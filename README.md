# 🎓 Lecture Transcription System

Transcribe academic lecture audio files into dual-format Obsidian Markdown - exact verbatim and study-ready notes.

## 📁 Project Structure

```
transcriptor/
├── transcribe.py           # Main transcription script
├── config.py               # Hardcoded paths and settings
├── filename_parser.py      # Parse COURSE-TX-CXX format
├── audio_processor.py      # Audio chunking for large files
├── index_manager.py        # Auto-update course indexes
├── requirements.txt        # Python dependencies
├── .env                    # Environment variables (create this)
└── README.md              # This file
```

## 🎯 Features

- **Dual Output**: Generates both verbatim transcription AND structured study notes (Apuntes)
- **Filename-Based Organization**: Automatically parses `COURSE-TX-CXX.mp3` format
- **Course Management**: Auto-updates course index files
- **Large File Support**: Automatically chunks 1h+ lectures
- **No Timestamps**: Clean output optimized for studying
- **Obsidian Integration**: YAML frontmatter, tags, and wikilinks

## 📋 Filename Format

Audio files must follow this format:
```
COURSE-TX-CXX.mp3
```

**Examples:**
- `AIDA-T1-C01.mp3` (AIDA course, Tema 1, Clase 01)
- `PIVA-T3-C15.mp3` (PIVA course, Tema 3, Clase 15)
- `XDOM-T2-C07.mp3` (XDOM course, Tema 2, Clase 07)

**Valid courses:** AIDA, PIVA, XDOM

## 🚀 Setup

### 1. Install Dependencies

```bash
# Install Python dependencies
pip install -r requirements.txt

# Install ffmpeg (required for audio processing)
# Ubuntu/Debian:
sudo apt-get install ffmpeg

# macOS:
brew install ffmpeg

# Windows:
choco install ffmpeg
```

### 2. Configure Environment

Create a `.env` file in the transcriptor directory:

```bash
GOOG_API_KEY=your_gemini_api_key_here
```

Get your API key from: https://makersuite.google.com/app/apikey

### 3. WSL/Windows Setup

Since you're running from WSL but accessing Obsidian on Windows:

The files are automatically saved to the Windows filesystem at:
```
C:\GCED\GCED_vault\GCED\
```

This is configured in `config.py` as:
```python
VAULT_BASE_PATH = Path("/mnt/c/GCED/GCED_vault/GCED")
```

Make sure your Obsidian vault is opened at `C:\GCED\GCED_vault` on Windows.

### Simplified Usage (Recommended)

You can use the `transcribe.sh` wrapper execution without manually activating the virtual environment:

```bash
./transcribe.sh input/AIDA/AIDA-T1-C01.mp3
```

#### Create a Shortcut (Alias)

To run the command from anywhere just by typing `transcribe`, add this alias to your shell config (`.bashrc` or `.zshrc`):

```bash
alias transcribe='/home/mplanas/gced/transcriptor/transcribe.sh'
```

Then you can simply run:
```bash
transcribe input/AIDA/AIDA-T1-C01.mp3
```

### Manual Usage

```bash
# Activate venv first
source venv/bin/activate


### Output Location

Files are created in your **Windows filesystem** (accessible from WSL):
```
/mnt/c/GCED/GCED_vault/GCED/{COURSE}/transcriptions/{course-tx-cxx}/
```

Which appears in Windows as:
```
C:\GCED\GCED_vault\GCED\{COURSE}\transcriptions\{course-tx-cxx}\
```

**Example for AIDA-T1-C01.mp3:**
```
C:\GCED\GCED_vault\GCED\AIDA\transcriptions\aida-t1-c01\
├── verbatim.md      # Exact word-for-word transcription
├── apuntes.md       # Structured study notes
└── (course index updated automatically)
```

## 📄 Output Format

### 1. verbatim.md

Exact word-for-word transcription including all filler words, false starts, and verbal tics.

```markdown
---
course: AIDA
tema: 1
clase: 1
lecture_id: AIDA-T1-C01
duration: 01:15:30
date: 2024-01-15T10:30:00
type: verbatim
tags: [aida, clase, verbatim]
---

# AIDA-T1-C01 - Transcripción Literal

So, um, today we're going to talk about... [exact transcription continues]
```

### 2. apuntes.md

Clean, structured study notes with:
- Executive summary
- Organized topics with headers
- Key concepts and definitions
- Action items/homework

```markdown
---
course: AIDA
tema: 1
clase: 1
lecture_id: AIDA-T1-C01
duration: 01:15:30
date: 2024-01-15T10:30:00
type: apuntes
tags: [aida, clase, apuntes]
---

# AIDA-T1-C01 - Apuntes de Clase

> 📄 [[verbatim|Ver Transcripción Literal]]

## Executive Summary

- Key point 1 from the lecture
- Key point 2 from the lecture
- Key point 3 from the lecture

## Main Topics

### Topic 1 Title

Clean, structured content with **important terms** highlighted...

## Key Concepts and Definitions

- **Term 1**: Definition...
- **Term 2**: Definition...

## Action Items

- [ ] Homework assignment 1
- [ ] Reading for next class

---

## Related

- [[../index|Volver al Índice de AIDA]]
```

### 3. Course Index

Automatically updated at `C:\GCED\GCED_vault\GCED\{COURSE}\transcriptions\index.md`:

```markdown
# AIDA - Transcripciones de Clases

*Última actualización: 2024-01-15 14:30*

**Total de clases: 15**

## Tema 1
- **C01**: [[aida-t1-c01/apuntes|Apuntes]] | [[aida-t1-c01/verbatim|Transcripción]]
- **C02**: [[aida-t1-c02/apuntes|Apuntes]] | [[aida-t1-c02/verbatim|Transcripción]]

## Tema 2
- **C05**: [[aida-t2-c05/apuntes|Apuntes]] | [[aida-t2-c05/verbatim|Transcripción]]

## Etiquetas

#aida #clases #transcripciones

## Enlaces

- [[../AIDA|Volver al Curso AIDA]]
- [[../../index|Inicio del Vault GCED]]
```

## ⚙️ Configuration

### Environment Variables

| Variable | Required | Description |
|----------|----------|-------------|
| `GOOG_API_KEY` | Yes | Google Gemini API key |

### Settings in config.py

| Setting | Default | Description |
|---------|---------|-------------|
| `VAULT_BASE_PATH` | `C:/GCED/GCED_vault/GCED` | Base path for all outputs |
| `CHUNK_DURATION` | 1800 (30min) | Max segment size for large files |
| `CHUNK_OVERLAP` | 10 seconds | Overlap between chunks |
| `GEMINI_MODEL` | `gemini-2.0-flash` | AI model for transcription |

## 🔧 Troubleshooting

### "Invalid filename format"
Ensure your file follows the pattern: `COURSE-TX-CXX.mp3`
- Valid: `AIDA-T1-C01.mp3`
- Invalid: `AIDA-T1-L01.mp3` (use C for Clase)

### "ffmpeg not found"
Install ffmpeg using your package manager (see Setup section).

### API Rate Limits
If you hit rate limits:
- Reduce chunk duration in config.py: `CHUNK_DURATION = 900` (15min)
- Wait a few minutes between lectures
- Consider upgrading your Gemini API tier

### Long Processing Times
For 1-hour lecture:
- Verbatim transcription: ~5-10 minutes
- Notes generation: ~5-10 minutes
- Total: ~10-20 minutes per lecture

### Out of Memory
If processing fails:
- Reduce chunk size: `CHUNK_DURATION = 600` (10min)
- Close other applications
- Use smaller audio files

## 💡 Best Practices

1. **Naming**: Always use the exact format `COURSE-TX-CXX.mp3`
2. **One at a time**: Process one lecture per command
3. **Keep originals**: Audio files are not referenced in output, but keep them for backup
4. **Course index**: Check the index.md file to see all your transcriptions
5. **Study workflow**: Use apuntes.md for studying, verbatim.md for exact quotes

## 🎯 Workflow Example

```bash
# 1. Record lecture and save as AIDA-T1-C05.mp3

# 2. Transcribe
python3 transcribe.py AIDA-T1-C05.mp3

# 3. Output created at:
#    C:\GCED\GCED_vault\GCED\AIDA\transcriptions\aida-t1-c05\

# 4. Open Obsidian and navigate to the course index
#    All lectures listed with links to notes and verbatim

# 5. Study using apuntes.md, reference verbatim.md for exact quotes
```

## 📜 License

MIT License - Feel free to use and modify!
# voice2vault

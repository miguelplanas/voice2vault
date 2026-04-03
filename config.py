"""
Configuration for Lecture Transcription System.
Hardcoded paths and settings for the GCED vault structure.
"""

from pathlib import Path

# Base vault path - WSL path to Windows filesystem
# This maps to C:\GCED\GCED_vault\GCED on Windows
VAULT_BASE_PATH = Path("/mnt/c/GCED/GCED_vault/GCED")

# Transcriptions subfolder within each course
TRANSCRIPTIONS_SUBFOLDER = "transcriptions"

# Supported audio formats
AUDIO_EXTENSIONS = {'.mp3', '.wav', '.m4a', '.flac', '.ogg', '.aac', '.wma'}

# Valid courses
VALID_COURSES = {'AIDA', 'PIVA', 'XDOM'}

# Filename pattern: COURSE-TX-CXX.mp3
# Examples: AIDA-T1-C01.mp3, PIVA-T3-C15.mp3, XDOM-T2-C07.mp3
FILENAME_PATTERN = r'^(AIDA|PIVA|XDOM)-(T|P)(\d+)-C(\d{2,})\.mp3$'

# Gemini model configuration
GEMINI_MODEL = "gemini-3.1-pro-preview"
GEMINI_TIMEOUT = 600  # seconds

# Chunking configuration for large files
CHUNK_DURATION = 1800  # 30 minutes
CHUNK_OVERLAP = 10     # 10 seconds overlap

# Output filenames
VERBATIM_FILENAME = "verbatim.md"
NOTES_FILENAME = "apuntes.md"
INDEX_FILENAME = "index.md"

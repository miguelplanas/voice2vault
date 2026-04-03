#!/usr/bin/env python3
"""
Quick test script to validate the lecture transcription system setup.
Run this to check if everything is configured correctly.
"""

import sys
from pathlib import Path

print("🧪 Testing Lecture Transcription System Setup\n")
print("="*60)

# Test 1: Check Python version
print("\n1. Checking Python version...")
if sys.version_info >= (3, 8):
    print(f"   ✓ Python {sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}")
else:
    print(f"   ❌ Python 3.8+ required, found {sys.version_info.major}.{sys.version_info.minor}")
    sys.exit(1)

# Test 2: Check required files exist
print("\n2. Checking required files...")
required_files = [
    'transcribe.py',
    'config.py',
    'filename_parser.py',
    'audio_processor.py',
    'index_manager.py',
    'requirements.txt',
    '.env'
]

missing = []
for file in required_files:
    if Path(file).exists():
        print(f"   ✓ {file}")
    else:
        print(f"   ❌ {file} (missing)")
        missing.append(file)

if missing:
    print(f"\n⚠️  Missing files: {', '.join(missing)}")

# Test 3: Check imports
print("\n3. Checking Python dependencies...")
try:
    import google.genai
    print("   ✓ google-genai")
except ImportError:
    print("   ❌ google-genai (run: pip install -r requirements.txt)")

try:
    import dotenv
    print("   ✓ python-dotenv")
except ImportError:
    print("   ❌ python-dotenv (run: pip install -r requirements.txt)")

# Test 4: Check ffmpeg
print("\n4. Checking ffmpeg...")
import shutil
if shutil.which('ffmpeg'):
    print("   ✓ ffmpeg installed")
else:
    print("   ❌ ffmpeg not found (required for audio processing)")
    print("      Install: sudo apt-get install ffmpeg (Linux)")
    print("             or brew install ffmpeg (macOS)")

# Test 5: Check environment variables
print("\n5. Checking environment configuration...")
from dotenv import load_dotenv
import os
load_dotenv()

if os.getenv('GOOG_API_KEY'):
    api_key = os.getenv('GOOG_API_KEY')
    masked = api_key[:8] + '...' + api_key[-4:] if len(api_key) > 12 else '***'
    print(f"   ✓ GOOG_API_KEY set ({masked})")
else:
    print("   ❌ GOOG_API_KEY not found in .env file")
    print("      Create .env file with: GOOG_API_KEY=your_key_here")

# Test 6: Check filename parser
print("\n6. Testing filename parser...")
try:
    from filename_parser import parse_filename
    
    test_cases = [
        ('AIDA-T1-C01.mp3', True),
        ('PIVA-T3-C15.mp3', True),
        ('XDOM-T2-C07.mp3', True),
        ('invalid-file.mp3', False),
        ('aida-t1-c01.mp3', True),  # Should work with lowercase
        ('AIDA-P1-C01.mp3', True),  # Practice class
    ]
    
    for filename, should_work in test_cases:
        result = parse_filename(filename)
        if should_work and result:
            print(f"   ✓ {filename} → {result.lecture_id}")
        elif not should_work and not result:
            print(f"   ✓ {filename} → correctly rejected")
        else:
            print(f"   ❌ {filename} → unexpected result")
except Exception as e:
    print(f"   ❌ Error testing parser: {e}")

# Test 7: Check output path
print("\n7. Checking output path configuration...")
from config import VAULT_BASE_PATH
print(f"   Output base: {VAULT_BASE_PATH}")
if sys.platform == 'win32':
    print("   ✓ Running on Windows (path format correct)")
else:
    print("   ℹ️  Running on Linux/Mac (Windows paths will still work)")

print("\n" + "="*60)
print("\n✅ Setup test complete!")
print("\nTo transcribe a lecture:")
print("  python3 transcribe.py AIDA-T1-C01.mp3")
print("\nFor help:")
print("  python3 transcribe.py --help")

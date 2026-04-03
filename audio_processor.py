"""
Audio processing utilities for chunking large audio files.
Supports splitting audio into manageable chunks with overlap.
"""

import os
import tempfile
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional
import shutil


@dataclass
class AudioSegment:
    """Represents a segment of audio."""
    path: str
    start_time: int  # seconds
    duration: int  # seconds
    
    @property
    def end_time(self) -> int:
        return self.start_time + self.duration


class AudioProcessor:
    """Process and chunk audio files for transcription."""
    
    def __init__(self):
        self.temp_dir = None
        self._check_ffmpeg()
    
    def _check_ffmpeg(self):
        """Check if ffmpeg is installed."""
        if not shutil.which('ffmpeg'):
            raise RuntimeError(
                "ffmpeg not found. Please install ffmpeg:\n"
                "  Ubuntu/Debian: sudo apt-get install ffmpeg\n"
                "  macOS: brew install ffmpeg\n"
                "  Windows: choco install ffmpeg"
            )
    
    def get_duration(self, audio_path: str) -> int:
        """Get audio duration in seconds using ffprobe."""
        cmd = [
            'ffprobe', '-v', 'error', '-show_entries', 'format=duration',
            '-of', 'default=noprint_wrappers=1:nokey=1', audio_path
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        duration = float(result.stdout.strip())
        return int(duration)
    
    def get_metadata(self, audio_path: str) -> dict:
        """Get audio file metadata."""
        cmd = [
            'ffprobe', '-v', 'quiet', '-print_format', 'json',
            '-show_format', '-show_streams', audio_path
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        import json
        return json.loads(result.stdout)
    
    def chunk_audio(
        self, 
        audio_path: str, 
        chunk_duration: int = 1800,  # 30 minutes
        overlap: int = 10
    ) -> List[AudioSegment]:
        """
        Split audio file into chunks with overlap.
        
        Args:
            audio_path: Path to audio file
            chunk_duration: Duration of each chunk in seconds
            overlap: Overlap between chunks in seconds
            
        Returns:
            List of AudioSegment objects
        """
        # Create temp directory
        self.temp_dir = tempfile.mkdtemp(prefix='transcriptor_')
        
        total_duration = self.get_duration(audio_path)
        segments = []
        
        # Calculate chunks
        start = 0
        chunk_num = 0
        
        while start < total_duration:
            # Calculate end time for this chunk
            end = min(start + chunk_duration, total_duration)
            actual_duration = end - start
            
            # Create chunk filename
            chunk_filename = f"chunk_{chunk_num:03d}.mp3"
            chunk_path = os.path.join(self.temp_dir, chunk_filename)
            
            # Extract chunk using ffmpeg
            self._extract_chunk(audio_path, chunk_path, start, actual_duration)
            
            segments.append(AudioSegment(
                path=chunk_path,
                start_time=start,
                duration=actual_duration
            ))
            
            # Move to next chunk (with overlap)
            start = end - overlap
            chunk_num += 1
            
            # Break if we've reached the end
            if end >= total_duration:
                break
        
        return segments
    
    def _extract_chunk(self, input_path: str, output_path: str, start: int, duration: int):
        """Extract a chunk of audio using ffmpeg."""
        cmd = [
            'ffmpeg', '-y', '-i', input_path,
            '-ss', str(start),
            '-t', str(duration),
            '-c:a', 'libmp3lame', '-q:a', '2',
            '-ar', '16000',  # 16kHz for better speech recognition
            '-ac', '1',  # Mono
            output_path
        ]
        
        result = subprocess.run(cmd, capture_output=True, text=True)
        
        if result.returncode != 0:
            raise RuntimeError(f"ffmpeg error: {result.stderr}")
    
    def cleanup(self):
        """Clean up temporary files."""
        if self.temp_dir and os.path.exists(self.temp_dir):
            import shutil
            shutil.rmtree(self.temp_dir)
            self.temp_dir = None
    
    def __del__(self):
        """Destructor to ensure cleanup."""
        self.cleanup()

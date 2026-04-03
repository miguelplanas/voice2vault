"""
Parse filename format: COURSE-TX-CXX.mp3
Examples: AIDA-T1-C01.mp3, PIVA-T3-C15.mp3, XDOM-T2-C07.mp3
"""

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from config import VALID_COURSES, FILENAME_PATTERN, VAULT_BASE_PATH, TRANSCRIPTIONS_SUBFOLDER


@dataclass
class LectureInfo:
    """Represents parsed lecture information."""
    course: str           # AIDA, PIVA, or XDOM
    topic_number: int     # T{X} -> X
    clase_number: int     # C{XX} -> XX
    type: str             # 'T' (Teoria) or 'P' (Practica)
    filename: str         # Original filename
    
    @property
    def lecture_id(self) -> str:
        """Generate lecture identifier."""
        return f"{self.course}-{self.type}{self.topic_number}-C{self.clase_number:02d}"
    
    @property
    def folder_name(self) -> str:
        """Generate folder name for this lecture."""
        return self.lecture_id.lower()
    
    @property
    def output_path(self) -> Path:
        """Generate full output path for this lecture."""
        return VAULT_BASE_PATH / self.course / TRANSCRIPTIONS_SUBFOLDER / self.folder_name
    
    @property
    def course_transcriptions_path(self) -> Path:
        """Get the transcriptions folder for this course."""
        return VAULT_BASE_PATH / self.course / TRANSCRIPTIONS_SUBFOLDER


def parse_filename(filename: str) -> Optional[LectureInfo]:
    """
    Parse filename in format COURSE-TX-CXX.mp3.
    
    Args:
        filename: The audio filename (e.g., "AIDA-T1-C01.mp3")
        
    Returns:
        LectureInfo object or None if parsing fails
    """
    # Get just the filename without path
    basename = Path(filename).name
    
    match = re.match(FILENAME_PATTERN, basename, re.IGNORECASE)
    
    if not match:
        return None
    
    course = match.group(1).upper()
    type_code = match.group(2).upper() # T or P
    topic_num = int(match.group(3))
    clase_num = int(match.group(4))
    
    if course not in VALID_COURSES:
        return None
    
    return LectureInfo(
        course=course,
        topic_number=topic_num,
        clase_number=clase_num,
        type=type_code,
        filename=basename
    )


def validate_and_parse(filepath: str) -> LectureInfo:
    """
    Validate and parse a lecture audio file path.
    
    Args:
        filepath: Full path to the audio file
        
    Raises:
        ValueError: If filename format is invalid
    """
    info = parse_filename(filepath)
    
    if info is None:
        raise ValueError(
            f"Invalid filename format: {filepath}\n"
            f"Expected format: COURSE-(T|P)X-CXX.mp3\n"
            f"Examples: AIDA-T1-C01.mp3, PIVA-P3-C15.mp3"
        )
    
    return info

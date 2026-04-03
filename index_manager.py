"""
Manage course index files for Obsidian.
Auto-updates index.md in each course's transcriptions folder.
"""

from pathlib import Path
from typing import List
from datetime import datetime

from config import INDEX_FILENAME
from filename_parser import LectureInfo


class IndexManager:
    """Manages the index of transcribed lectures for each course."""
    
    def __init__(self):
        self.indexes = {}  # Cache for course indexes
    
    def update_course_index(self, transcriptions_path: Path, new_lecture: LectureInfo):
        """
        Update the index.md file for a course when a new lecture is added.
        
        Args:
            transcriptions_path: Path to course's transcriptions folder
            new_lecture: LectureInfo for the newly transcribed lecture
        """
        # Ensure the directory exists
        transcriptions_path.mkdir(parents=True, exist_ok=True)
        
        # Get all existing lecture folders
        lectures = self._get_existing_lectures(transcriptions_path)
        
        # Add the new lecture if not already present
        lecture_entry = {
            'course': new_lecture.course,
            'topic': new_lecture.topic_number,
            'clase': new_lecture.clase_number,
            'type': new_lecture.type,
            'id': new_lecture.lecture_id,
            'folder': new_lecture.folder_name
        }
        
        # Check if already exists (update if needed)
        existing = [l for l in lectures if l['id'] == lecture_entry['id']]
        if not existing:
            lectures.append(lecture_entry)
        
        # Sort by topic number, then lecture number
        lectures.sort(key=lambda x: (x['topic'], x['clase']))
        
        # Generate index content
        index_content = self._generate_index(lectures, new_lecture.course)
        
        # Write index file
        index_path = transcriptions_path / INDEX_FILENAME
        with open(index_path, 'w', encoding='utf-8') as f:
            f.write(index_content)
        
        return index_path
    
    def _get_existing_lectures(self, transcriptions_path: Path) -> List[dict]:
        """Scan existing lecture folders in the transcriptions directory."""
        lectures = []
        
        if not transcriptions_path.exists():
            return lectures
        
        for folder in transcriptions_path.iterdir():
            if folder.is_dir():
                # Try to parse folder name
                folder_name = folder.name
                parts = folder_name.split('-')
                
                if len(parts) == 3:
                    try:
                        course = parts[0].upper()
                        type_char = parts[1][0].upper() # T or P
                        topic = int(parts[1][1:])
                        clase = int(parts[2][1:]) # Remove 'l' or 'c' prefix
                        
                        lectures.append({
                            'course': course,
                            'topic': topic,
                            'clase': clase,
                            'type': type_char,
                            'id': folder_name.upper(),
                            'folder': folder_name
                        })
                    except (ValueError, IndexError):
                        continue
        
        return lectures
    
    def _generate_index(self, lectures: List[dict], course: str) -> str:
        """Generate the markdown content for the index in Spanish."""
        lines = []
        
        # Title
        lines.append(f"# {course} - Transcripciones de Clases")
        lines.append("")
        
        # Last updated
        lines.append(f"*Última actualización: {datetime.now().strftime('%Y-%m-%d %H:%M')}*")
        lines.append("")
        
        # Summary
        lines.append(f"**Total de clases: {len(lectures)}**")
        lines.append("")
        
        # Group by topic
        current_topic = None
        for lecture in lectures:
            if lecture['topic'] != current_topic:
                current_topic = lecture['topic']
                lines.append(f"## Tema {current_topic}")
                lines.append("")
            
            # Lecture entry with links
            folder = lecture['folder']
            clase_num = lecture['clase']
            type_label = "Práctica" if lecture.get('type') == 'P' else "Clase"
            icon = "🧪" if lecture.get('type') == 'P' else "📘"
            
            lines.append(f"- {icon} **{type_label} {clase_num:02d}**: [[{folder}/apuntes|Apuntes]] | [[{folder}/verbatim|Transcripción]]")
        
        lines.append("")
        
        # Tags
        lines.append("## Etiquetas")
        lines.append("")
        lines.append(f"#{course.lower()} #clases #transcripciones")
        lines.append("")
        
        # Links section
        lines.append("## Enlaces")
        lines.append("")
        lines.append("- [[../{course}|Volver al Curso {course}]]")
        lines.append("- [[../../index|Inicio del Vault GCED]]")
        lines.append("")
        
        return "\n".join(lines)

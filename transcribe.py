r"""
Lecture Transcription System
Transcribes lecture audio files to Obsidian-compatible Markdown.

Filename format: COURSE-TX-CXX.mp3
Output: C:\GCED\GCED_vault\GCED\{COURSE}\transcriptions\{course-tx-cxx}\
"""

import os
import sys
import time
import json
import argparse
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Optional

from google import genai
from dotenv import load_dotenv

from config import (
    GEMINI_MODEL, GEMINI_TIMEOUT, CHUNK_DURATION, CHUNK_OVERLAP,
    VERBATIM_FILENAME, NOTES_FILENAME, AUDIO_EXTENSIONS
)
from filename_parser import validate_and_parse, LectureInfo
from audio_processor import AudioProcessor, AudioSegment
from index_manager import IndexManager

load_dotenv()


class LectureTranscriptionService:
    """Service for transcribing lecture audio files."""
    
    # Contexts for each course
    COURSE_CONTEXTS = {
        'AIDA': 'Análisis de Imagen y Datos Audiovisuales',
        'PIVA': 'Procesamiento de Imagen, Vídeo y Audio',
        'XDOM': 'Gestión y Modelización de Datos Ómicos'
    }

    # Prompts for dual transcription (Spanish)
    VERBATIM_PROMPT = """Transcribe esta grabación de la clase EXACTAMENTE palabra por palabra en ESPAÑOL.

Requisitos:
- Incluye CADA palabra hablada (incluyendo muletillas: eh, um, bueno, pues)
- Incluye falsetes y auto-correcciones
- Incluye tics verbales exactos y repeticiones
- Añade puntuación SOLO donde el hablante hace pausas naturales
- NO limpies, resumas ni reestructurees nada
- NO añadas marcas de tiempo
- Devuelve únicamente el texto de la transcripción en español"""

    NOTES_PROMPT = """Crea unos APUNTES DE ESTUDIO PREMIUM, altamente estructurados y visualmente ricos para estudiar en Obsidian.

CONTEXTO DE LA ASIGNATURA:
{context}

OBJETIVO:
Generar el MEJOR material de estudio posible a partir de la transcripción. Prioriza la claridad, la jerarquía visual y la distinción entre conceptos clave y detalles secundarios.

CRÍTICO - INTEGRIDAD DE LA INFORMACIÓN:
1.  **NO INVENTES NADA**: Solo usa información presente en el audio. Si no se menciona, no lo añadas. Tu trabajo es estructurar, no crear contenido nuevo.
2.  **Citas Verbatim**: Para puntos CRÍTICOS o definiciones muy específicas, incluye fragmentos literales del profesor entre comillas para capturar el matiz exacto. Ejemplo: *"Como dijo el profesor: 'La clave aquí es que la varianza no cambia'..."*

ESTILO Y FORMATO (CRÍTICO - OBSIDIAN MARKDOWN):
1.  **Destaca lo Importante**:
    -   Usa `> [!IMPORTANT] Título` para conceptos fundamentales, teoremas o ideas centrales.
    -   Usa `> [!TIP] Consejo` para trucos o recomendaciones prácticas.
    -   Usa `> [!WARNING] Atencion` para errores comunes o advertencias.
    -   Usa `> [!NOTE] Nota` para aclaraciones.

2.  **Definiciones Clave**:
    -   Para cada término técnico nuevo, usa ESTE FORMATO EXACTO:
        > [!Definición]
        > **Término**: Definición clara y concisa basada en el audio.

3.  **Jerarquía Visual**:
    -   Usa **negrita** para conceptos importantes.
    -   Usa *cursiva* para énfasis.
    -   Usa listas para evitar muros de texto.

INSTRUCCIONES DE CONTENIDO:
1.  **Profundidad Teórica**: Explica el "por qué" y el "cómo" basándote SOLO en el audio.
2.  **Contexto**: Usa el contexto ({context}) para desambiguar, pero no para añadir info externa.
3.  **Audio-Centric**: Ignora referencias visuales (slides) si no se explican verbalmente.

ESTRUCTURA DE SALIDA:
1.  **Conceptos Clave del Segmento**: Breve lista.
2.  **Desarrollo Detallado**: El cuerpo principal.
3.  **Glosario del Segmento**: Recopilación de definiciones.

IDIOMA: Español.
NO incluyas marcas de tiempo.
"""
    
    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or os.getenv("GOOG_API_KEY")
        if not self.api_key:
            raise ValueError("GOOG_API_KEY not found in environment variables")
        
        self.client = genai.Client(api_key=self.api_key)
        self.audio_processor = AudioProcessor()
        self.index_manager = IndexManager()
        # Model configuration is handled in generate_content
    
    def transcribe_lecture(self, audio_file_path: str) -> Dict[str, Path]:
        """
        Transcribe a lecture audio file.
        
        Args:
            audio_file_path: Path to audio file (e.g., AIDA-T1-C01.mp3)
            
        Returns:
            Dictionary with paths to generated files
        """
        print(f"\n{'='*70}")
        print(f" Lecture Transcription System")
        print(f"{'='*70}\n")
        
        # Validate and parse filename
        print(" Parsing filename...")
        lecture_info = validate_and_parse(audio_file_path)
        print(f"   Course: {lecture_info.course}")
        print(f"   Tema: {lecture_info.topic_number}")
        print(f"   Clase: {lecture_info.clase_number}")
        # Convert WSL path to Windows-style for display
        wsl_path = str(lecture_info.output_path)
        windows_path = wsl_path.replace('/mnt/c/', 'C:\\\\').replace('/', '\\\\')
        print(f"   Output: {windows_path}")
        
        # Get course context
        course_context = self.COURSE_CONTEXTS.get(lecture_info.course, "Asignatura universitaria técnica")
        print(f"   Context: {course_context}")

        # Format prompt with context
        formatted_notes_prompt = self.NOTES_PROMPT.format(context=course_context)
        
        # Check file exists
        audio_path = Path(audio_file_path)
        if not audio_path.exists():
            raise FileNotFoundError(f"Audio file not found: {audio_file_path}")
        
        # Create output directory
        output_path = lecture_info.output_path
        output_path.mkdir(parents=True, exist_ok=True)
        print(f"    Output directory ready\n")
        
        # Get audio metadata
        print(" Analyzing audio...")
        duration = self.audio_processor.get_duration(audio_file_path)
        print(f"   Duration: {self._format_duration(duration)}\n")
        
        # Chunk if needed
        if duration > CHUNK_DURATION:
            print(f"Splitting into {CHUNK_DURATION}s chunks...")
            segments = self.audio_processor.chunk_audio(
                audio_file_path, CHUNK_DURATION, CHUNK_OVERLAP
            )
        else:
            segments = [AudioSegment(
                path=audio_file_path,
                start_time=0,
                duration=duration
            )]
        
        print(f"   Processing {len(segments)} segment(s)\n")
        
        # Transcribe each segment with BOTH prompts
        verbatim_texts = []
        notes_texts = []
        
        for i, segment in enumerate(segments, 1):
            print(f" Segment {i}/{len(segments)}")
            
            try:
                # Get verbatim transcription
                print("    Getting verbatim transcription...")
                verbatim = self._transcribe_segment(segment, self.VERBATIM_PROMPT)
                verbatim_texts.append(verbatim)
                
                # Get notes version
                print("    Generating study notes...")
                notes = self._transcribe_segment(segment, formatted_notes_prompt)
                notes_texts.append(notes)
                
                print(f"    Done ({len(verbatim)} chars verbatim, {len(notes)} chars notes)\n")
                
            except Exception as e:
                print(f"    Error on segment {i}: {e}\n")
                error_msg = f"[Transcription failed for segment {i}]"
                verbatim_texts.append(error_msg)
                notes_texts.append(error_msg)
        
        # Combine all segments
        full_verbatim = "\n\n".join(verbatim_texts)
        full_notes = "\n\n".join(notes_texts)
        
        # Generate metadata
        metadata = {
            'course': lecture_info.course,
            'topic_number': lecture_info.topic_number,
            'clase_number': lecture_info.clase_number,
            'lecture_id': lecture_info.lecture_id,
            'filename': lecture_info.filename,
            'duration_seconds': duration,
            'duration_formatted': self._format_duration(duration),
            'transcribed_at': datetime.now().strftime('%Y-%m-%d'),
            'segments': len(segments),
            'gemini_model': GEMINI_MODEL
        }
        
        # Save files
        print(" Saving files...")
        
        # 1. Save verbatim
        verbatim_path = output_path / VERBATIM_FILENAME
        verbatim_content = self._format_verbatim_markdown(lecture_info, full_verbatim, metadata)
        with open(verbatim_path, 'w', encoding='utf-8') as f:
            f.write(verbatim_content)
        print(f"    {VERBATIM_FILENAME}")
        
        # 2. Save notes
        notes_path = output_path / NOTES_FILENAME
        notes_content = self._format_notes_markdown(lecture_info, full_notes, metadata)
        with open(notes_path, 'w', encoding='utf-8') as f:
            f.write(notes_content)
        print(f"    {NOTES_FILENAME}")
        
        # 4. Update course index
        print("\n Updating course index...")
        index_path = self.index_manager.update_course_index(
            lecture_info.course_transcriptions_path,
            lecture_info
        )
        print(f"    {index_path.name}")
        
        print(f"\n{'='*70}")
        print(" Transcription complete!")
        print(f"{'='*70}\n")
        
        return {
            'verbatim': verbatim_path,
            'notes': notes_path,
            'index': index_path
        }
    
    def _transcribe_segment(self, segment: AudioSegment, prompt: str) -> str:
        """Transcribe a single audio segment with given prompt."""
        # Upload file using new SDK
        audio_file = self.client.files.upload(file=segment.path)
        
        # Wait for processing
        while audio_file.state.name == "PROCESSING":
            time.sleep(2)
            audio_file = self.client.files.get(name=audio_file.name)
        
        if audio_file.state.name == "FAILED":
            raise Exception("Audio processing failed in Gemini")
        
        # Generate transcription using new SDK
        response = self.client.models.generate_content(
            model=GEMINI_MODEL,
            contents=[audio_file, prompt],
            config={"max_output_tokens": 8192} # Ensure long outputs are handled
        )
        
        return response.text
    
    def _format_verbatim_markdown(self, lecture: LectureInfo, text: str, metadata: dict) -> str:
        """Format verbatim transcription as markdown."""
        lines = []
        
        # YAML frontmatter
        lines.append("---")
        lines.append(f"course: {lecture.course}")
        lines.append(f"tema: {lecture.topic_number}")
        lines.append(f"clase: {lecture.clase_number}")
        lines.append(f"lecture_id: {lecture.lecture_id}")
        lines.append(f"duration: {metadata['duration_formatted']}")
        lines.append(f"date: {metadata['transcribed_at']}")
        lines.append(f"type: verbatim")
        lecture_type = "teoria" if lecture.type == 'T' else "practica"
        lines.append(f"tags: [{lecture.course.lower()}, {lecture_type}, verbatim]")
        lines.append("---")
        lines.append("")
        
        # Title
        lines.append(f"# {lecture.lecture_id} - Transcripción Literal")
        lines.append("")
        
        # Content
        lines.append(text)
        lines.append("")
        
        return "\n".join(lines)
    
    def _format_notes_markdown(self, lecture: LectureInfo, text: str, metadata: dict) -> str:
        """Format study notes as markdown."""
        lines = []
        
        # YAML frontmatter
        lines.append("---")
        lines.append(f"course: {lecture.course}")
        lines.append(f"tema: {lecture.topic_number}")
        lines.append(f"clase: {lecture.clase_number}")
        lines.append(f"lecture_id: {lecture.lecture_id}")
        lines.append(f"duration: {metadata['duration_formatted']}")
        lines.append(f"date: {metadata['transcribed_at']}")
        lines.append(f"type: apuntes")
        lecture_type = "teoria" if lecture.type == 'T' else "practica"
        lines.append(f"tags: [{lecture.course.lower()}, {lecture_type}, apuntes]")
        lines.append("---")
        lines.append("")
        
        # Title
        lines.append(f"# {lecture.lecture_id} - Apuntes de Clase")
        lines.append("")
        
        # Link to verbatim
        lines.append(f"> 📄 [[verbatim|Ver Transcripción Literal]]")
        lines.append("")
        
        # Content (already formatted by Gemini in Spanish)
        lines.append(text)
        lines.append("")
        
        # Footer links
        lines.append("---")
        lines.append("")
        lines.append("## Relacionado")
        lines.append("")
        lines.append(f"- [[../index|Volver al Índice de {lecture.course}]]")
        
        return "\n".join(lines)
    
    def _format_duration(self, seconds: int) -> str:
        """Format seconds to HH:MM:SS."""
        hours = seconds // 3600
        minutes = (seconds % 3600) // 60
        secs = seconds % 60
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def main():
    parser = argparse.ArgumentParser(
        description='Transcribe lecture audio files to Obsidian Markdown',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Filename format: COURSE-TX-CXX.mp3
Examples: AIDA-T1-C01.mp3, PIVA-T3-C15.mp3, XDOM-T2-C07.mp3

Output location: C:\\GCED\\GCED_vault\\GCED\\{COURSE}\\transcriptions\\
        """
    )
    parser.add_argument('input', help='Path to lecture audio file')
    
    args = parser.parse_args()
    
    try:
        service = LectureTranscriptionService()
        result = service.transcribe_lecture(args.input)
        
        print("Generated files:")
        for key, path in result.items():
            # Convert WSL path to Windows-style for display
            windows_path = str(path).replace('/mnt/c/', 'C:\\\\').replace('/', '\\\\')
            print(f"  {key}: {windows_path}")
        
    except Exception as e:
        print(f"\n Error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()

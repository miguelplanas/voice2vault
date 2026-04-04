"""
Assemble Obsidian-compatible Markdown files with YAML frontmatter.
"""

from datetime import date
from pathlib import Path
from typing import Optional

from app.models import ClassType, CLASS_TYPE_LABELS, CLASS_TYPE_ICONS


def _slugify(text: str) -> str:
    """Simple slug — lowercase, spaces to hyphens, strip special chars."""
    import re
    return re.sub(r"[^\w-]", "", text.lower().replace(" ", "-"))


class MarkdownFormatter:
    """Build verbatim.md and notes.md content strings."""

    def format_verbatim(
        self,
        transcript: str,
        subject_name: str,
        subject_slug: str,
        topic_number: int,
        topic_name: Optional[str],
        class_type: ClassType,
        class_number: int,
        duration_seconds: int,
        asr_provider: str,
        notes_rel_path: str,
    ) -> str:
        tags = [subject_slug, "verbatim", class_type.value]
        if topic_name:
            tags.append(_slugify(topic_name))

        topic_label = topic_name or f"Topic {topic_number}"
        type_label = CLASS_TYPE_LABELS[class_type]

        lines = [
            "---",
            f"subject: {subject_name}",
            f"subject_slug: {subject_slug}",
            f"topic: {topic_number}",
            f"topic_name: {topic_label}",
            f"class_type: {class_type.value}",
            f"class_number: {class_number}",
            f"duration: {self._fmt_duration(duration_seconds)}",
            f"date: {date.today().isoformat()}",
            f"type: verbatim",
            f"asr_provider: {asr_provider}",
            f"tags: [{', '.join(tags)}]",
            "---",
            "",
            f"# {subject_name} — {type_label} {class_number:02d} (Verbatim)",
            f"*Topic {topic_number}: {topic_label}*",
            "",
            f"> 📝 [[notes|View Study Notes]]",
            "",
            "---",
            "",
            transcript,
            "",
        ]
        return "\n".join(lines)

    def format_notes(
        self,
        notes_text: str,
        subject_name: str,
        subject_slug: str,
        topic_number: int,
        topic_name: Optional[str],
        class_type: ClassType,
        class_number: int,
        duration_seconds: int,
        llm_model: str,
        verbatim_rel_path: str,
        index_rel_path: str,
    ) -> str:
        tags = [subject_slug, "notes", class_type.value]
        if topic_name:
            tags.append(_slugify(topic_name))

        topic_label = topic_name or f"Topic {topic_number}"
        type_label = CLASS_TYPE_LABELS[class_type]
        icon = CLASS_TYPE_ICONS[class_type]

        lines = [
            "---",
            f"subject: {subject_name}",
            f"subject_slug: {subject_slug}",
            f"topic: {topic_number}",
            f"topic_name: {topic_label}",
            f"class_type: {class_type.value}",
            f"class_number: {class_number}",
            f"duration: {self._fmt_duration(duration_seconds)}",
            f"date: {date.today().isoformat()}",
            f"type: notes",
            f"llm_model: {llm_model}",
            f"tags: [{', '.join(tags)}]",
            "---",
            "",
            f"# {icon} {subject_name} — {type_label} {class_number:02d}",
            f"*Topic {topic_number}: {topic_label}*",
            "",
            f"> 📄 [[verbatim|View Verbatim Transcript]]  |  [[{index_rel_path}|Back to Index]]",
            "",
            "---",
            "",
            notes_text,
            "",
            "---",
            "",
            "## Related",
            "",
            f"- [[verbatim|Verbatim Transcript]]",
            f"- [[{index_rel_path}|{subject_name} — Class Index]]",
            "",
        ]
        return "\n".join(lines)

    @staticmethod
    def _fmt_duration(seconds: int) -> str:
        h = seconds // 3600
        m = (seconds % 3600) // 60
        s = seconds % 60
        return f"{h:02d}:{m:02d}:{s:02d}"

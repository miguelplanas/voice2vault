"""
Auto-generates and updates the subject-level index.md file in the vault.
Groups entries by topic, shows all class types with appropriate icons.
"""

import logging
import tempfile
from datetime import datetime
from pathlib import Path
from typing import List, Optional
from dataclasses import dataclass

from app.models import ClassType, CLASS_TYPE_ICONS, CLASS_TYPE_LABELS, parse_class_type

logger = logging.getLogger(__name__)


@dataclass
class IndexEntry:
    topic_number: int
    topic_name: Optional[str]
    class_type: ClassType
    class_number: int
    vault_relative: str  # path relative to vault root (for wikilinks)


class IndexManager:
    """Manages the transcriptions/index.md for a subject."""

    def update(
        self,
        index_path: Path,
        subject_name: str,
        subject_slug: str,
        new_entry: IndexEntry,
    ) -> None:
        """
        Add new_entry to (or update) the index file at index_path.
        Creates the file if it doesn't exist.
        """
        index_existed = index_path.exists()
        transcriptions_dir = index_path.parent
        entries = self._scan_existing(transcriptions_dir) if index_existed else []

        if index_existed and len(entries) == 0:
            subdirs = (
                list(transcriptions_dir.iterdir())
                if transcriptions_dir.exists()
                else []
            )
            topic_dirs = [
                d for d in subdirs if d.is_dir() and d.name.startswith("topic-")
            ]
            logger.warning(
                "Index existed at %s but scan found 0 entries. "
                "transcriptions_dir=%s, subdirs=%s, topic_dirs=%s",
                index_path,
                transcriptions_dir,
                [d.name for d in subdirs],
                [d.name for d in topic_dirs],
            )
        else:
            logger.debug(
                "Index scan: found %d entries for %s", len(entries), transcriptions_dir
            )

        # Add if not already present (idempotent)
        key = (new_entry.topic_number, new_entry.class_type, new_entry.class_number)
        if not any(
            (e.topic_number, e.class_type, e.class_number) == key for e in entries
        ):
            entries.append(new_entry)

        entries.sort(key=lambda e: (e.topic_number, e.class_type.value, e.class_number))
        content = self._render(entries, subject_name, subject_slug)
        self._atomic_write(index_path, content)

    def _scan_existing(self, transcriptions_dir: Path) -> List[IndexEntry]:
        """Scan existing lecture folders and parse them back into IndexEntry objects."""
        entries: List[IndexEntry] = []
        try:
            topic_dirs = list(transcriptions_dir.iterdir())
        except Exception as exc:
            logger.error(
                "Cannot read transcriptions_dir %s: %s", transcriptions_dir, exc
            )
            return entries
        for topic_dir in topic_dirs:
            if not topic_dir.is_dir() or not topic_dir.name.startswith("topic-"):
                continue
            try:
                topic_num = int(topic_dir.name.split("-")[1])
            except (IndexError, ValueError):
                continue

            for lecture_dir in topic_dir.iterdir():
                if not lecture_dir.is_dir():
                    continue
                parts = lecture_dir.name.rsplit("-", 1)
                if len(parts) != 2:
                    continue
                type_str, num_str = parts
                try:
                    class_type = parse_class_type(type_str)
                    class_num = int(num_str)
                    if class_type is None:
                        continue
                except (ValueError, KeyError):
                    continue

                rel = f"{transcriptions_dir.parent.name}/transcriptions/{topic_dir.name}/{lecture_dir.name}"
                entries.append(
                    IndexEntry(
                        topic_number=topic_num,
                        topic_name=None,
                        class_type=class_type,
                        class_number=class_num,
                        vault_relative=rel,
                    )
                )
        return entries

    @staticmethod
    def _render(entries: List[IndexEntry], subject_name: str, subject_slug: str) -> str:
        lines = [
            f"# {subject_name} — Class Index",
            "",
            f"*Last updated: {datetime.now().strftime('%Y-%m-%d %H:%M')}*",
            f"**Total classes: {len(entries)}**",
            "",
        ]

        current_topic = None
        for e in entries:
            if e.topic_number != current_topic:
                current_topic = e.topic_number
                topic_label = e.topic_name or f"Topic {e.topic_number}"
                lines += [f"## {topic_label}", ""]

            icon = CLASS_TYPE_ICONS[e.class_type]
            label = CLASS_TYPE_LABELS[e.class_type]
            lines.append(
                f"- {icon} **{label} {e.class_number:02d}**: "
                f"[[{e.vault_relative}/notes|Notes]] | "
                f"[[{e.vault_relative}/verbatim|Verbatim]]"
            )

        lines += [
            "",
            f"#{subject_slug} #index #transcriptions",
            "",
        ]
        return "\n".join(lines)

    @staticmethod
    def _atomic_write(path: Path, content: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", dir=path.parent, delete=False
        ) as handle:
            handle.write(content)
            tmp_path = Path(handle.name)
        tmp_path.replace(path)

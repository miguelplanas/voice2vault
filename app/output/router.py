"""
Dynamic vault path resolution based on taxonomy (subject, topic, class type).

Output structure:
  {vault_root}/{subject_slug}/transcriptions/topic-{N}/{class_type}-{class_number:02d}/
      ├── verbatim.md
      └── notes.md
"""

from dataclasses import dataclass
from pathlib import Path

from app.models import ClassType


@dataclass
class LectureRoute:
    """Resolved paths and metadata for a single lecture output."""
    output_dir: Path        # Directory where verbatim.md + notes.md are written
    verbatim_path: Path
    notes_path: Path
    index_path: Path        # subject's transcriptions/index.md
    vault_relative: str     # vault-relative string for frontmatter / DB storage


class VaultRouter:
    """Resolves output paths in the Obsidian vault from taxonomy metadata."""

    VERBATIM_FILENAME = "verbatim.md"
    NOTES_FILENAME = "notes.md"
    INDEX_FILENAME = "index.md"

    def __init__(self, vault_root: Path):
        self.vault_root = vault_root

    def resolve(
        self,
        subject_slug: str,
        topic_number: int,
        class_type: ClassType,
        class_number: int,
    ) -> LectureRoute:
        """
        Compute all output paths for a lecture.

        Args:
            subject_slug: URL-safe subject identifier (e.g. "machine-learning")
            topic_number: Integer topic/unit number
            class_type: ClassType enum value
            class_number: Class sequence number within the topic

        Returns:
            LectureRoute with all resolved paths.
        """
        transcriptions_dir = (
            self.vault_root / subject_slug / "transcriptions"
        )
        topic_dir = transcriptions_dir / f"topic-{topic_number:02d}"
        lecture_dir = topic_dir / f"{class_type.value}-{class_number:02d}"

        lecture_dir.mkdir(parents=True, exist_ok=True)

        vault_relative = (
            f"{subject_slug}/transcriptions/"
            f"topic-{topic_number:02d}/"
            f"{class_type.value}-{class_number:02d}"
        )

        return LectureRoute(
            output_dir=lecture_dir,
            verbatim_path=lecture_dir / self.VERBATIM_FILENAME,
            notes_path=lecture_dir / self.NOTES_FILENAME,
            index_path=transcriptions_dir / self.INDEX_FILENAME,
            vault_relative=vault_relative,
        )

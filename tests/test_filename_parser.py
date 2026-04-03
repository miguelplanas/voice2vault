
import unittest
from pathlib import Path
import sys
import os

# Add parent directory to path to import modules
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from filename_parser import parse_filename, LectureInfo
from config import VAULT_BASE_PATH, TRANSCRIPTIONS_SUBFOLDER

class TestFilenameParser(unittest.TestCase):
    def test_theory_filename(self):
        """Test parsing of theory class filenames (T prefix)"""
        filename = "AIDA-T1-C01.mp3"
        info = parse_filename(filename)
        self.assertIsNotNone(info)
        self.assertEqual(info.course, "AIDA")
        self.assertEqual(info.topic_number, 1)
        self.assertEqual(info.clase_number, 1)
        self.assertEqual(info.lecture_id, "AIDA-T1-C01")
        self.assertEqual(info.folder_name, "aida-t1-c01")
        self.assertEqual(info.type, 'T')

    def test_practice_filename(self):
        """Test parsing of practice class filenames (P prefix)"""
        filename = "AIDA-P1-C01.mp3"
        info = parse_filename(filename)
        self.assertIsNotNone(info)
        self.assertEqual(info.course, "AIDA")
        self.assertEqual(info.type, 'P')
        self.assertEqual(info.lecture_id, "AIDA-P1-C01")
        self.assertEqual(info.folder_name, "aida-p1-c01")

    def test_invalid_filenames(self):
        """Test invalid filenames"""
        invalid_cases = [
            "INVALID-T1-C01.mp3", # Invalid course
            "AIDA-X1-C01.mp3",    # Invalid type (X)
            "AIDA-T1.mp3",        # Missing class
            "AIDA-C01.mp3",       # Missing topic
        ]
        for filename in invalid_cases:
            info = parse_filename(filename)
            self.assertIsNone(info, f"Should return None for {filename}")

if __name__ == '__main__':
    unittest.main()

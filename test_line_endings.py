import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.sort_markdown_tables import main


class FileEndingsTest(unittest.TestCase):
    def test_sort_keeps_each_line_ending_and_missing_final_newline(self):
        header = b"Intro\r\n\n| Name | Value |\r\n| --- | --- |\n"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "example.md"
            path.write_bytes(header + b"| B | 2 |\r\n| A | 1 |")
            with patch.dict(os.environ, {"GITHUB_OUTPUT": ""}):
                self.assertEqual(main(["--files", str(path)]), 0)
            self.assertEqual(path.read_bytes(), header + b"| A | 1 |\r\n| B | 2 |")

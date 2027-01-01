import unittest

from scripts.sort_markdown_tables import sort_markdown_tables


class CodeFenceTest(unittest.TestCase):
    def test_only_the_table_outside_the_fence_is_sorted(self):
        header = "| Name | Cost |\n| --- | --- |\n"
        rows = "| Z | 2 |\n| A | 1 |\n"
        for fence in ("~~~~", "`" * 4):
            with self.subTest(fence=fence):
                example = f"  {fence}md\n{fence[:3]}\n{header}{rows}{fence}\n"
                result = sort_markdown_tables(
                    example + header + rows, "1", "column", "asc", False, 2
                )
                self.assertEqual(result.changed_tables, 1)
                self.assertEqual(result.content, example + header + "| A | 1 |\n| Z | 2 |\n")

    def test_unclosed_fence_protects_the_remaining_example(self):
        text = "~~~\n| x | y |\n| --- | --- |\n| b | b |\n| a | a |\n"
        result = sort_markdown_tables(text, "1", "column", "asc", False, 2)
        self.assertEqual(result.content, text)

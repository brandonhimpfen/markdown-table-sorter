#!/usr/bin/env python3
"""Sort Markdown tables in one or more Markdown files."""

from __future__ import annotations

import argparse
import glob
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List, Tuple



@dataclass
class SortResult:
    content: str
    changed_tables: int


def parse_bool(value: str) -> bool:
    return str(value).strip().lower() in {"1", "true", "yes", "y", "on"}


def split_markdown_row(row: str) -> List[str]:
    """Split a pipe table row while respecting escaped pipes."""
    text = row.strip()
    if text.startswith("|"):
        text = text[1:]
    if text.endswith("|"):
        text = text[:-1]

    cells: List[str] = []
    current: List[str] = []
    escaped = False

    for char in text:
        if char == "|" and not escaped:
            cells.append("".join(current).strip())
            current = []
            escaped = False
            continue
        current.append(char)
        escaped = char == "\\" and not escaped
        if char != "\\":
            escaped = False

    cells.append("".join(current).strip())
    return cells


def is_alignment_cell(cell: str) -> bool:
    cell = cell.strip()
    if len(cell) < 3:
        return False
    if cell.startswith(":"):
        cell = cell[1:]
    if cell.endswith(":"):
        cell = cell[:-1]
    return len(cell) >= 3 and set(cell) == {"-"}


def is_alignment_row(row: str) -> bool:
    cells = split_markdown_row(row)
    return len(cells) >= 2 and all(is_alignment_cell(cell) for cell in cells)


def is_table_row(row: str) -> bool:
    stripped = row.strip()
    return stripped.startswith("|") and stripped.endswith("|") and stripped.count("|") >= 2


def normalize_cell(value: str, case_sensitive: bool) -> str:
    cleaned = re.sub(r"<[^>]+>", "", value)
    cleaned = re.sub(r"[`*_~\[\]()]", "", cleaned)
    cleaned = " ".join(cleaned.split())
    return cleaned if case_sensitive else cleaned.lower()


def column_index_from_input(column: str, headers: List[str]) -> int:
    column = column.strip()
    if column.isdigit():
        index = int(column) - 1
        if index < 0 or index >= len(headers):
            raise ValueError(f"Column number {column} is outside the table width of {len(headers)}.")
        return index

    normalized_headers = [" ".join(header.split()).lower() for header in headers]
    target = " ".join(column.split()).lower()
    if target not in normalized_headers:
        raise ValueError(f"Column header '{column}' was not found. Available headers: {', '.join(headers)}")
    return normalized_headers.index(target)


def sort_table_block(
    block: List[str],
    column: str,
    mode: str,
    order: str,
    case_sensitive: bool,
    min_rows: int,
) -> Tuple[List[str], bool]:
    if len(block) < 3 or not is_alignment_row(block[1]):
        return block, False

    header = block[0]
    alignment = block[1]
    body = block[2:]

    if len(body) < min_rows:
        return block, False

    headers = split_markdown_row(header)
    reverse = order == "desc"

    if mode == "alphabetic":
        def sort_key(row: str) -> str:
            return normalize_cell(" ".join(split_markdown_row(row)), case_sensitive)
    else:
        index = column_index_from_input(column, headers)

        def sort_key(row: str) -> str:
            cells = split_markdown_row(row)
            value = cells[index] if index < len(cells) else ""
            return normalize_cell(value, case_sensitive)

    sorted_body = sorted(body, key=sort_key, reverse=reverse)
    sorted_block = [header, alignment, *sorted_body]
    return sorted_block, sorted_block != block


def sort_markdown_tables(
    content: str,
    column: str,
    mode: str,
    order: str,
    case_sensitive: bool,
    min_rows: int,
) -> SortResult:
    lines = content.splitlines(keepends=True)
    output: List[str] = []
    changed_tables = 0
    index = 0
    fence = ""

    while index < len(lines):
        line_text = lines[index].rstrip("\n\r")
        marker = re.match(r"^ {0,3}(`{3,}|~{3,})(.*)$", line_text)
        if fence or marker:
            if fence:
                if marker and marker[1].startswith(fence) and not marker[2].strip():
                    fence = ""
            elif marker[1][0] == "~" or "`" not in marker[2]:
                fence = marker[1]
            output.append(lines[index])
            index += 1
            continue

        next_line_text = lines[index + 1].rstrip("\n\r") if index + 1 < len(lines) else ""

        if is_table_row(line_text) and is_alignment_row(next_line_text):
            block_lines: List[str] = []
            endings: List[str] = []

            while index < len(lines) and is_table_row(lines[index].rstrip("\n\r")):
                raw = lines[index]
                ending = "\n" if raw.endswith("\n") else ""
                if raw.endswith("\r\n"):
                    ending = "\r\n"
                block_lines.append(raw.rstrip("\n\r"))
                endings.append(ending)
                index += 1

            sorted_block, changed = sort_table_block(
                block_lines,
                column=column,
                mode=mode,
                order=order,
                case_sensitive=case_sensitive,
                min_rows=min_rows,
            )
            if changed:
                changed_tables += 1

            output.extend(line + (endings[i] if i < len(endings) else "\n") for i, line in enumerate(sorted_block))
            continue

        output.append(lines[index])
        index += 1

    return SortResult(content="".join(output), changed_tables=changed_tables)


def expand_files(patterns: str) -> List[Path]:
    paths: List[Path] = []
    for pattern in [part.strip() for part in patterns.split(",") if part.strip()]:
        matches = glob.glob(pattern, recursive=True)
        paths.extend(Path(match) for match in matches if Path(match).is_file())

    unique_paths = sorted(set(paths))
    ignored_parts = {".git", "node_modules", ".venv", "venv", "dist", "build"}
    return [path for path in unique_paths if not ignored_parts.intersection(path.parts)]


def write_github_output(changed_files: int, changed_tables: int) -> None:
    output_path = os.environ.get("GITHUB_OUTPUT")
    if not output_path:
        return
    with open(output_path, "a", encoding="utf-8") as handle:
        handle.write(f"changed-files={changed_files}\n")
        handle.write(f"changed-tables={changed_tables}\n")


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Sort Markdown tables alphabetically or by column.")
    parser.add_argument("--files", default="**/*.md")
    parser.add_argument("--column", default="1")
    parser.add_argument("--order", choices=["asc", "desc"], default="asc")
    parser.add_argument("--mode", choices=["column", "alphabetic"], default="column")
    parser.add_argument("--case-sensitive", default="false")
    parser.add_argument("--check", default="false")
    parser.add_argument("--min-rows", default="2")
    args = parser.parse_args(argv)

    case_sensitive = parse_bool(args.case_sensitive)
    check = parse_bool(args.check)

    try:
        min_rows = int(args.min_rows)
    except ValueError:
        print("::error::min-rows must be an integer.", file=sys.stderr)
        return 2

    files = expand_files(args.files)
    changed_files = 0
    changed_tables = 0

    for path in files:
        original = path.read_text(encoding="utf-8")
        try:
            result = sort_markdown_tables(
                original,
                column=args.column,
                mode=args.mode,
                order=args.order,
                case_sensitive=case_sensitive,
                min_rows=min_rows,
            )
        except ValueError as exc:
            print(f"::error file={path}::{exc}", file=sys.stderr)
            return 2

        if result.content != original:
            changed_files += 1
            changed_tables += result.changed_tables
            if check:
                print(f"::error file={path}::Markdown tables are not sorted.", file=sys.stderr)
            else:
                path.write_text(result.content, encoding="utf-8")
                print(f"Sorted {result.changed_tables} table(s) in {path}")

    write_github_output(changed_files, changed_tables)

    if check and changed_files:
        print(f"{changed_files} file(s) contain unsorted Markdown tables.", file=sys.stderr)
        return 1

    print(f"Markdown Table Sorter complete. Changed files: {changed_files}. Changed tables: {changed_tables}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

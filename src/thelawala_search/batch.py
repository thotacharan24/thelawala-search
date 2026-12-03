"""UTF-8 JSONL batch search command."""

import argparse
import json
import sys
from pathlib import Path
from typing import Optional, Sequence

from .config import OUTPUT_DIR, PROJECT_ROOT, DataValidationError
from .data_loader import resolve_data_directory
from .engine import SearchEngine


def run(
    source: Path,
    destination: Path,
    data_dir: Optional[Path] = None,
    *,
    mode: str = "demo",
) -> int:
    """Run one initialized engine against every input line, preserving query text."""
    input_path = Path(source)
    output_path = Path(destination)
    if not input_path.is_file():
        raise FileNotFoundError(f"Input query file does not exist: {input_path}")
    if input_path.resolve() == output_path.resolve():
        raise DataValidationError("Input and output paths must be different files.")
    engine = SearchEngine(resolve_data_directory(mode, data_dir))
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with input_path.open("r", encoding="utf-8", newline="") as input_file, output_path.open(
        "w", encoding="utf-8", newline="\n"
    ) as output_file:
        for line in input_file:
            query = line[:-2] if line.endswith("\r\n") else line[:-1] if line.endswith(("\n", "\r")) else line
            output_file.write(
                json.dumps(
                    {"query": query, "results": engine.search(query)},
                    ensure_ascii=False,
                )
                + "\n"
            )
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Search grocery queries from a UTF-8 text file.")
    parser.add_argument("--input", type=Path, default=PROJECT_ROOT / "queries.txt")
    parser.add_argument("--output", type=Path, default=OUTPUT_DIR / "batch_results.jsonl")
    parser.add_argument("--data-dir", type=Path, default=None)
    parser.add_argument("--mode", choices=("demo", "original"), default="demo")
    args = parser.parse_args(argv)
    try:
        run(args.input, args.output, args.data_dir, mode=args.mode)
    except (OSError, DataValidationError) as error:
        print(f"Batch search failed: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

import argparse
import sys
from pathlib import Path

from . import DEFAULT_STUBS, run, to_json, to_markdown
from .report import COMMAND


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog=COMMAND,
        description="Report how much of Indigo's API the pytest-indigo mock covers.",
    )
    parser.add_argument(
        "--stubs",
        type=Path,
        default=DEFAULT_STUBS,
        help="the Indigo stubs package to audit against (default: indigo-stubs in this checkout)",
    )
    parser.add_argument(
        "--json", action="store_true", help="write JSON instead of Markdown"
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        help="write to this file instead of standard output",
    )
    args = parser.parse_args(argv)

    if not (args.stubs / "__init__.pyi").is_file():
        parser.error(f"no Indigo stubs found at {args.stubs}; pass --stubs")

    result = run(args.stubs)
    write = to_json if args.json else to_markdown
    text = write(result, stubs=f"{args.stubs.name}/")

    if args.output:
        args.output.write_text(text)
    else:
        sys.stdout.write(text)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

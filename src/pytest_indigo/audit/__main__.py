import argparse
import sys
from pathlib import Path

from . import (
    DEFAULT_STUBS,
    run,
    run_usage,
    to_json,
    to_markdown,
    to_usage_json,
    to_usage_markdown,
)
from .report import COMMAND
from .usage_report import usage_command


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog=COMMAND,
        description=(
            "Report how much of Indigo's API the pytest-indigo mock covers, or, with --usage, "
            "which unimplemented APIs plugins use."
        ),
    )
    parser.add_argument(
        "--stubs",
        type=Path,
        default=DEFAULT_STUBS,
        help="the Indigo stubs package to audit against (default: indigo-stubs in this checkout)",
    )
    parser.add_argument(
        "--usage",
        nargs="+",
        metavar="PATH",
        help="scan these plugin folders for the Indigo APIs they use, instead of reporting coverage",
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

    if args.usage:
        missing = [path for path in args.usage if not Path(path).is_dir()]
        if missing:
            parser.error(f"not a folder: {', '.join(missing)}")
        usage = run_usage([Path(path) for path in args.usage], args.stubs)
        if args.json:
            text = to_usage_json(usage)
        else:
            text = to_usage_markdown(usage, usage_command(args.usage))
    else:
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

import argparse
import subprocess
import sys
from pathlib import Path

from . import (
    DEFAULT_STUBS,
    ScaffoldError,
    run,
    run_scaffold,
    run_usage,
    to_json,
    to_markdown,
    to_usage_json,
    to_usage_markdown,
)
from .check import REPORTS, check, update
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
        "--scaffold",
        action="store_true",
        help=(
            "edit the mock in place: add @not_implemented to empty members, and add missing members with the "
            "stubs' signatures"
        ),
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help=(
            f"fail if any member is empty or missing, or if {' or '.join(REPORTS)} next to the stubs don't match "
            "a fresh audit"
        ),
    )
    parser.add_argument(
        "--update",
        action="store_true",
        help=f"write {' and '.join(REPORTS)} next to the stubs",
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

    modes = [name for name in ("scaffold", "check", "update") if getattr(args, name)]
    if modes:
        others = [
            f"--{name}"
            for name in ("scaffold", "check", "update", "usage", "json", "output")
            if name != modes[0] and getattr(args, name)
        ]
        if others:
            parser.error(f"--{modes[0]} can't be combined with {', '.join(others)}")
    if args.scaffold:
        return scaffold_command(args.stubs)
    if args.check:
        return check_command(args.stubs)
    if args.update:
        return update_command(args.stubs)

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


def check_command(stubs: Path) -> int:
    problems = check(run(stubs), stubs)
    if problems:
        sys.stdout.write("\n".join(["Coverage audit failed.", "", *problems]) + "\n")
        return 1
    sys.stdout.write(
        f"Coverage audit passed: no member is empty or missing, and {' and '.join(REPORTS)} are up to date.\n"
    )
    return 0


def update_command(stubs: Path) -> int:
    changed = update(run(stubs), stubs)
    lines = [f"Updated {path}" for path in changed] or ["The reports are up to date."]
    sys.stdout.write("\n".join(lines) + "\n")
    return 0


def scaffold_command(stubs: Path) -> int:
    try:
        plan = run_scaffold(stubs)
    except ScaffoldError as error:
        sys.stderr.write(f"error: {error}\n")
        return 1

    changed = plan.apply()
    lines = [
        f"Added @not_implemented to {len(plan.decorated)} empty members.",
        f"Added {len(plan.added)} missing members.",
        f"Created {len(plan.classes)} missing classes.",
        f"Added {len(plan.wired)} classes, submodules and attributes to the mock module.",
    ]
    if changed:
        lines += ["", "Changed:", *[f"  {path}" for path in changed]]
        lines += ["", "Format them with: ruff format && ruff check --fix"]
    if plan.skipped:
        lines += ["", "Skipped:", *[f"  {reason}" for reason in plan.skipped]]
    sys.stdout.write("\n".join(lines) + "\n")

    if plan.again:
        # The new classes' members are added by a run that imports the mock as it now is
        sys.stdout.write("\nRunning again for the new classes' members.\n\n")
        sys.stdout.flush()
        command = [sys.executable, "-m", "pytest_indigo.audit", "--scaffold"]
        return subprocess.run([*command, "--stubs", str(stubs)], check=False).returncode
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""SnapMatte CLI: `snapmatte removebg` for a one-off cutout and
`snapmatte migrate` to move an existing remove.bg codebase over."""

import argparse
import sys
from pathlib import Path
from typing import List, Optional

from . import __version__
from .client import SnapMatte
from .errors import SnapMatteError

_CODE_EXT = {
    ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs",
    ".py", ".rb", ".php", ".go", ".rs", ".java", ".sh",
    ".json", ".txt", ".md", ".yml", ".yaml",
}
_SKIP_DIR = {"node_modules", ".git", "dist", "build", ".next", "vendor", "__pycache__"}
_FROM = "api.remove.bg"
_TO = "api.snapmatte.com"


def main(argv: Optional[List[str]] = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    parser = argparse.ArgumentParser(prog="snapmatte", add_help=True)
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command")

    p_rm = sub.add_parser("removebg", help="Remove the background from one image")
    p_rm.add_argument("input")
    p_rm.add_argument("-o", "--out")
    p_rm.add_argument("-m", "--model")
    p_rm.add_argument("-k", "--key")

    p_mig = sub.add_parser("migrate", help="Move a remove.bg codebase to SnapMatte")
    p_mig.add_argument("path", nargs="?", default=".")
    p_mig.add_argument("--write", action="store_true")

    args = parser.parse_args(argv)
    if args.command == "removebg":
        return _removebg(args)
    if args.command == "migrate":
        return _migrate(args)
    parser.print_help()
    return 0


def _removebg(args) -> int:
    inp = Path(args.input)
    out = args.out or str(inp.with_name(inp.stem + "-nobg.png"))
    try:
        client = SnapMatte(api_key=args.key) if args.key else SnapMatte()
    except SnapMatteError as err:
        sys.stderr.write("%s\n" % err.message)
        return 1
    try:
        result = client.remove_background(inp.read_bytes(), model=args.model)
        Path(out).write_bytes(result.image)
        credits = ""
        if result.credits_charged is not None:
            n = result.credits_charged
            credits = " (%d credit%s)" % (n, "" if n == 1 else "s")
        sys.stdout.write("Wrote %s%s\n" % (out, credits))
        return 0
    except SnapMatteError as err:
        sys.stderr.write("Failed: %s\n" % err.message)
        return 1


def _migrate(args) -> int:
    root = Path(args.path).resolve()
    files = _walk(root)
    hit_files = 0
    hit_lines = 0

    for file in files:
        try:
            content = file.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        if _FROM not in content:
            continue

        hit_files += 1
        sys.stdout.write("\n%s\n" % file)
        for i, line in enumerate(content.splitlines(), start=1):
            if _FROM in line:
                hit_lines += 1
                sys.stdout.write("  %d  - %s\n" % (i, line.strip()))
                sys.stdout.write("      + %s\n" % line.replace(_FROM, _TO).strip())

        if args.write:
            file.write_text(content.replace(_FROM, _TO), encoding="utf-8")

    sys.stdout.write("\n")
    if hit_files == 0:
        sys.stdout.write("No remove.bg references found. Nothing to change.\n")
        return 0
    where = "%d line%s in %d file%s" % (
        hit_lines, "" if hit_lines == 1 else "s",
        hit_files, "" if hit_files == 1 else "s",
    )
    if args.write:
        sys.stdout.write("Updated %s. Next: swap your remove.bg key for a SnapMatte key.\n" % where)
    else:
        sys.stdout.write("Found %s. Re-run with --write to apply, then swap your key.\n" % where)
    return 0


def _walk(path: Path) -> List[Path]:
    if path.is_file():
        return [path]
    out: List[Path] = []
    for child in sorted(path.iterdir()):
        if child.is_dir():
            if child.name not in _SKIP_DIR and not child.name.startswith("."):
                out.extend(_walk(child))
        elif child.suffix in _CODE_EXT or child.name.startswith(".env"):
            out.append(child)
    return out


if __name__ == "__main__":
    sys.exit(main())

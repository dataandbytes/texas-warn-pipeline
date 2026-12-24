"""Texas WARN layoff notices: state spreadsheets in, tested Power BI report out."""
import argparse
import os
import shutil
import sys
import tempfile
from pathlib import Path

from . import clean, report, source, validate


def swap(stage: Path, out: Path) -> None:
    """Replace the old outputs in one step, or leave every one of them as it was."""
    old, moved = stage / "old", []
    try:
        for part in (Path("data/curated"), Path("powerbi")):
            if (out / part).exists():
                (old / part).parent.mkdir(parents=True, exist_ok=True)
                os.rename(out / part, old / part)
                moved.append((old / part, out / part))
            (out / part).parent.mkdir(parents=True, exist_ok=True)
            os.rename(stage / part, out / part)
    except OSError as e:
        for was, target in moved:
            if target.exists():
                shutil.rmtree(target)
            os.rename(was, target)
        raise OSError(f"a file is in use, so nothing was changed. Close the report in Power BI Desktop, "
                      f"and any window open on its folder, then build again ({e})") from e


def pipeline(root: Path, out: Path, force: bool = False, **switches) -> dict:
    """Saved workbooks in, CSVs and Power BI project out."""
    data = root / "data"
    tables = clean.clean(source.read_raw(data), clean.load_aliases(data / "reference" / "aliases.csv"))
    bad = validate.problems(tables)
    if bad:
        raise clean.DataError("validation failed:\n  " + "\n  ".join(bad))
    retrieved = max(e["retrieved_at"] for e in source.load_manifest(data).values())[:10]
    report.guard(out / "powerbi", force)
    out.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=".build-", dir=out))
    try:
        clean.write_curated(tables, stage / "data" / "curated")
        report.build(tables, retrieved, stage / "powerbi", **switches)
        swap(stage, out)
    finally:
        shutil.rmtree(stage, ignore_errors=True)
    return tables


def outputs(root: Path) -> dict[str, bytes]:
    files = [*(root / "data" / "curated").glob("*.csv"), *report.generated(root / "powerbi")]
    # Git may check text out with CRLF on Windows; line endings are not a difference in content.
    return {p.relative_to(root).as_posix(): p.read_bytes().replace(b"\r\n", b"\n") for p in files}


def check(root: Path) -> list[str]:
    """Rebuild in a temporary folder and list every file that differs from the committed one."""
    with tempfile.TemporaryDirectory() as t:
        pipeline(root, Path(t))
        fresh, saved = outputs(Path(t)), outputs(root)
    return sorted(k for k in fresh.keys() | saved.keys() if fresh.get(k) != saved.get(k))


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="texas-warn", description=__doc__)
    p.add_argument("--root", type=Path, default=Path.cwd(), help="project folder (default: current folder)")
    sub = p.add_subparsers(dest="command", required=True)
    f = sub.add_parser("fetch", help="download the state's workbooks (the only step that uses the internet)")
    f.add_argument("--allow-shrink", action="store_true", help="accept a workbook with fewer rows than last time")
    b = sub.add_parser("build", help="rebuild the CSVs and the Power BI project from the saved workbooks")
    b.add_argument("--force", action="store_true", help="overwrite report files edited since the last build")
    f = sub.add_parser("flip", help="build a copy with both page switches in another position, for verify.ps1 -Root")
    f.add_argument("out", type=Path)
    sub.add_parser("check", help="prove that the committed outputs match a fresh rebuild")
    a = p.parse_args(argv)
    if not (a.root / "data" / "sources.toml").exists():
        print(f"Stopped: {a.root} is not the project folder. Go there first, or use --root", file=sys.stderr)
        return 1
    try:
        if a.command == "fetch":
            print("\n".join(source.fetch(a.root / "data", allow_shrink=a.allow_shrink)))
        elif a.command == "build":
            t = pipeline(a.root, a.root, a.force)
            print(f"{len(t['notices']):,} notices, {sum(n['jobs'] or 0 for n in t['notices']):,} jobs, {len(t['excluded'])} rows excluded")
            print("Open", a.root / "powerbi" / f"{report.NAME}.pbip")
        elif a.command == "flip":
            pipeline(a.root, a.out, True, year=min(source.load_sources(a.root / "data")[1]), basis="Layoff date")
            print("Built", a.out)
        else:
            diff = check(a.root)
            if diff:
                print("These files differ from a fresh rebuild. Run: texas-warn build\n  " + "\n  ".join(diff[:20]))
                return 1
            print("Identical: committed outputs match a fresh rebuild")
    except (source.SourceError, clean.DataError, report.EditedError, OSError, ValueError) as e:
        print(f"Stopped: {e}", file=sys.stderr)
        return 1
    return 0

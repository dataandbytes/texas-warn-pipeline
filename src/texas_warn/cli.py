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


def aliases(data: Path) -> dict[tuple[str, str], str]:
    return clean.load_aliases(data / "reference" / "aliases.csv")


def validated(tables: dict) -> dict:
    """The same tables, or an error listing every problem."""
    bad = validate.problems(tables)
    if bad:
        raise clean.DataError("validation failed:\n  " + "\n  ".join(bad))
    return tables


def load(tables: dict, root: Path, out: Path, force: bool = False, **switches) -> None:
    """Write the CSVs and the Power BI project, all of them or none."""
    retrieved = max(e["retrieved_at"] for e in source.load_manifest(root / "data").values())[:10]
    report.guard(out / "powerbi", force)
    out.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=".build-", dir=out))
    try:
        clean.write_curated(tables, stage / "data" / "curated")
        report.build(tables, retrieved, stage / "powerbi", **switches)
        swap(stage, out)
    finally:
        shutil.rmtree(stage, ignore_errors=True)


def pipeline(root: Path, out: Path, force: bool = False, **switches) -> dict:
    """Saved workbooks in, CSVs and Power BI project out."""
    data = root / "data"
    tables = validated(clean.clean(source.read_raw(data), aliases(data)))
    load(tables, root, out, force, **switches)
    return tables


def summary(t: dict) -> str:
    return f"{len(t['notices']):,} notices, {sum(n['jobs'] or 0 for n in t['notices']):,} jobs, {len(t['excluded'])} rows excluded"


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
    r = sub.add_parser("run", help="fetch, build and check as one Prefect flow")
    r.add_argument("--no-fetch", action="store_true", help="start from the saved workbooks, without the internet")
    r.add_argument("--allow-shrink", action="store_true", help="accept a workbook with fewer rows than last time")
    r.add_argument("--force", action="store_true", help="overwrite report files edited since the last build")
    s = sub.add_parser("serve", help="run the flow on a schedule (needs a Prefect server)")
    s.add_argument("--cron", default="0 7 * * 1", help="when to run, Texas time (default: Mondays at 07:00)")
    sub.add_parser("test-alert", help="send a test message to the address that failed runs are reported to")
    a = p.parse_args(argv)
    if not (a.root / "data" / "sources.toml").exists():
        print(f"Stopped: {a.root} is not the project folder. Go there first, or use --root", file=sys.stderr)
        return 1
    try:
        if a.command == "fetch":
            print("\n".join(source.fetch(a.root / "data", allow_shrink=a.allow_shrink)))
        elif a.command == "build":
            t = pipeline(a.root, a.root, a.force)
            print(summary(t))
            print("Open", a.root / "powerbi" / f"{report.NAME}.pbip")
        elif a.command == "flip":
            pipeline(a.root, a.out, True, year=min(source.load_sources(a.root / "data")[1]), basis="Layoff date")
            print("Built", a.out)
        elif a.command in ("run", "serve", "test-alert"):
            try:
                from . import alerts, flow  # Prefect is optional, and slow to import
            except ModuleNotFoundError as e:
                if e.name != "prefect":
                    raise
                print("Stopped: this command needs Prefect. Install texas-warn[orchestrate]", file=sys.stderr)
                return 1
            if a.command == "run":
                flow.texas_warn(a.root.resolve(), fetch=not a.no_fetch, allow_shrink=a.allow_shrink, force=a.force)
            elif a.command == "serve":
                flow.serve(a.root.resolve(), a.cron)
            else:
                alerts.send("Texas WARN pipeline: test alert", "Alerts are working. No run has failed.", "info")
                print("Test alert sent")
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

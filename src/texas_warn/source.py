"""The state's workbooks: download them, record what was downloaded, read them back.

`fetch` is the only code in this project that uses the network.
"""
import hashlib
import io
import json
import tomllib
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import openpyxl

COLUMNS = ("NOTICE_DATE", "JOB_SITE_NAME", "COUNTY_NAME", "WDA_NAME", "TOTAL_LAYOFF_NUMBER",
           "LayOff_Date", "WFDD_RECEIVED_DATE", "CITY_NAME")


class SourceError(Exception):
    """The source is missing, altered, or not in the expected shape."""


def load_sources(data: Path) -> tuple[str, dict[int, str]]:
    cfg = tomllib.loads((data / "sources.toml").read_text(encoding="utf-8"))
    return cfg["page"], {int(y): u for y, u in sorted(cfg["files"].items())}


def load_manifest(data: Path) -> dict:
    path = data / "raw" / "manifest.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def read_workbook(content: bytes, name: str) -> list[dict]:
    """Rows of the first sheet, each with its Excel row number. Wrong headers are an error."""
    try:
        sheet = openpyxl.load_workbook(io.BytesIO(content), data_only=True).worksheets[0]
    except Exception as e:
        raise SourceError(f"{name}: not a readable Excel workbook ({e})") from e
    rows = sheet.iter_rows(values_only=True)
    header = next(rows, ())
    found = tuple(str(c).strip() for c in header if c is not None)
    if found != COLUMNS or tuple(header[:len(COLUMNS)]) != COLUMNS:
        raise SourceError(f"{name}: expected columns {COLUMNS}, found {found}")
    out = []
    for number, row in enumerate(rows, start=2):
        values = row[:len(COLUMNS)]
        if any(v is not None for v in values):
            out.append({"source_row": number, **dict(zip(COLUMNS, values))})
    if not out:
        raise SourceError(f"{name}: no data rows")
    return out


def read_raw(data: Path) -> dict[int, list[dict]]:
    """Every saved workbook, after proving each one is the file the manifest describes."""
    _, urls = load_sources(data)
    manifest, out = load_manifest(data), {}
    for year in urls:
        entry = manifest.get(str(year))
        if not entry:
            raise SourceError(f"{year}: listed in sources.toml but never fetched. Run: texas-warn fetch")
        path = data / "raw" / entry["file"]
        if not path.exists():
            raise SourceError(f"{path} is missing")
        content = path.read_bytes()
        if hashlib.sha256(content).hexdigest() != entry["sha256"]:
            raise SourceError(f"{path.name} does not match its recorded SHA-256. Restore it, or run: texas-warn fetch")
        out[year] = read_workbook(content, path.name)
    return out


def download(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "texas-warn-pipeline"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


def fetch(data: Path, get=download, now=None, allow_shrink=False) -> list[str]:
    """Download every workbook. Nothing is saved unless all of them pass the checks."""
    _, urls = load_sources(data)
    manifest, stamp = load_manifest(data), (now or datetime.now(timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ")
    log, changed = [], []
    for year, url in urls.items():
        content = get(url)
        name, old = url.rsplit("/", 1)[-1], manifest.get(str(year))
        sha, rows = hashlib.sha256(content).hexdigest(), len(read_workbook(content, name))
        if old and old["sha256"] == sha and (data / "raw" / name).exists():
            log.append(f"{year}: unchanged, {rows} rows")
            continue
        if old and rows < old["rows"] and not allow_shrink:
            raise SourceError(f"{name}: {old['rows']} rows last time, {rows} now. "
                              "Notices may have been removed. Check the source, then use --allow-shrink")
        changed.append((name, content))
        manifest[str(year)] = {"file": name, "url": url, "retrieved_at": stamp, "bytes": len(content), "rows": rows, "sha256": sha}
        log.append(f"{year}: {'updated' if old else 'new'}, {rows} rows")
    raw = data / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    for name, content in changed:
        (raw / name).write_bytes(content)
    if changed:
        (raw / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    return log

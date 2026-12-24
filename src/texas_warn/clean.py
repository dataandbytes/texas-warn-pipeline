"""Turn raw rows into one tidy table, and account for every row and job that is left out or changed.

Pure functions: no network, no clock, no randomness.
"""
import csv
import hashlib
import re
from datetime import date, datetime
from pathlib import Path

# A layoff date further than this from its notice is treated as a typing error (the source has 1930, 2010 and 2012).
IMPLAUSIBLE_DAYS = 730
# Kept, but flagged: notices filed long after the layoff. Many are late COVID filings; some may be wrong years.
LATE_NOTICE_DAYS = 180
# The state marks a revised notice by adding "Updated" or "(Updated March 2026)" to the site name.
UPDATED = re.compile(r"\(?\bupdated\b[^)]*\)?", re.I)

NOTICE_FIELDS = ("notice_id", "notice_date", "layoff_date", "received_date", "job_site", "city", "county",
                 "workforce_area", "jobs", "flags", "source_year", "source_row")
EXCLUDED_FIELDS = ("source_year", "source_row", "reason", "notice_date", "job_site", "city", "jobs")
RECONCILIATION_FIELDS = ("source_year", "file_rows", "carried_over_rows", "duplicate_rows", "superseded_rows", "kept_rows",
                         "file_jobs", "carried_over_jobs", "duplicate_jobs", "superseded_jobs", "kept_jobs")
QUALITY_FIELDS = ("rule", "issue", "treatment", "rows", "jobs")

RULES = {
    "carried_over": ("Prior-year notice repeated in a later file", "Excluded; the notice year's own file is used"),
    "duplicate": ("Row identical in all eight columns", "Excluded; first copy kept"),
    "superseded": ("Original of an updated notice, same job count", "Excluded; the update is used"),
    "update_unmatched": ("Marked updated, no original with same job count", "Kept; may overlap an earlier notice"),
    "jobs_missing": ("Job count is blank", "Kept as a notice; adds no jobs"),
    "layoff_date_missing": ("Layoff date is blank", "Kept; absent from layoff-date views"),
    "layoff_date_implausible": (f"Layoff date over {IMPLAUSIBLE_DAYS} days from notice", "Date blanked; notice kept"),
    "late_notice": (f"Notice over {LATE_NOTICE_DAYS} days after the layoff", "Kept unchanged; flagged for review"),
    "name_standardised": ("City or workforce area spelled differently", "Mapped using aliases.csv"),
}


class DataError(Exception):
    """A value the rules do not cover. Stops the build so that a person decides."""


def squash(value) -> str:
    return " ".join(str(value).split()) if value is not None else ""


def as_date(value, where: str) -> date | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    raise DataError(f"{where}: {value!r} is not a date")


def as_jobs(value, where: str) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != int(value) or value < 0:
        raise DataError(f"{where}: {value!r} is not a whole number of jobs")
    return int(value)


def load_aliases(path: Path) -> dict[tuple[str, str], str]:
    with path.open(encoding="utf-8", newline="") as f:
        return {(r["field"], r["source_value"]): r["standard_value"] for r in csv.DictReader(f)}


def parse(year: int, row: dict) -> dict:
    where = f"{year} file, row {row['source_row']}"
    out = {
        "source_year": year, "source_row": row["source_row"],
        "notice_date": as_date(row["NOTICE_DATE"], where), "layoff_date": as_date(row["LayOff_Date"], where),
        "received_date": as_date(row["WFDD_RECEIVED_DATE"], where), "job_site": squash(row["JOB_SITE_NAME"]),
        "city": squash(row["CITY_NAME"]), "county": squash(row["COUNTY_NAME"]),
        "workforce_area": squash(row["WDA_NAME"]), "jobs": as_jobs(row["TOTAL_LAYOFF_NUMBER"], where),
    }
    for field in ("notice_date", "job_site", "city", "county"):
        if not out[field]:
            raise DataError(f"{where}: {field} is blank")
    return out


CONTENT = ("notice_date", "layoff_date", "received_date", "job_site", "city", "county", "workforce_area", "jobs")


def content(row: dict) -> tuple:
    return tuple(row[f] for f in CONTENT)


def site_key(row: dict) -> tuple:
    """Site name without the update marker, spaces or punctuation, plus the city."""
    return re.sub(r"[^a-z0-9]", "", UPDATED.sub("", row["job_site"]).lower()), row["city"]


def resolve_updates(notices: list[dict]) -> list[dict]:
    """Remove and return originals that a later 'Updated' notice repeats.

    An update replaces the original only if the job count is the same. Otherwise it may be an extra
    round: one site filed 4,072 jobs, then an update for 33. Those are flagged, and both are kept.
    """
    replaced = []
    for update in [n for n in notices if UPDATED.search(n["job_site"])]:
        same = [n for n in notices if n is not update and update["jobs"] and n["jobs"] == update["jobs"] and site_key(n) == site_key(update)
                and 0 <= (update["notice_date"] - n["notice_date"]).days <= 365]
        if not same:
            update["flags"].append("update_unmatched")
        for original in same:
            notices.remove(original)
            replaced.append(original)
    return replaced


def clean(raw: dict[int, list[dict]], aliases: dict[tuple[str, str], str]) -> dict[str, list[dict]]:
    rows = [parse(year, r) for year in sorted(raw) for r in raw[year]]
    own = {content(r) for r in rows if r["notice_date"].year == r["source_year"]}
    seen, notices, excluded = set(), [], []
    tally = {rule: [0, 0] for rule in RULES}
    recon = {y: dict.fromkeys(RECONCILIATION_FIELDS, 0) | {"source_year": y} for y in sorted(raw)}

    def count(rule, row):
        tally[rule][0] += 1
        tally[rule][1] += row["jobs"] or 0

    for row in rows:
        year, key, jobs = row["source_year"], content(row), row["jobs"] or 0
        recon[year]["file_rows"] += 1
        recon[year]["file_jobs"] += jobs
        reason = None
        if row["notice_date"].year != year:
            # Safe to drop only if the notice year's own file really holds the same notice.
            if key not in own:
                raise DataError(f"{year} file, row {row['source_row']}: a {row['notice_date'].year} notice "
                                f"({row['job_site']}) that is not in the {row['notice_date'].year} file")
            reason = "carried_over"
        elif key in seen:
            reason = "duplicate"
        if reason:
            count(reason, row)
            recon[year][reason + "_rows"] += 1
            recon[year][reason + "_jobs"] += jobs
            excluded.append({"reason": reason, **row})
            continue
        seen.add(key)
        recon[year]["kept_rows"] += 1
        recon[year]["kept_jobs"] += jobs
        out, flags = dict(row), []
        # The ID depends only on the notice's content, so rows moving within a file do not change it.
        out["notice_id"] = hashlib.sha256("|".join(map(str, key)).encode()).hexdigest()[:12]
        if row["jobs"] is None:
            flags.append("jobs_missing")
        if row["layoff_date"] is None:
            flags.append("layoff_date_missing")
        else:
            gap = (row["layoff_date"] - row["notice_date"]).days
            if abs(gap) > IMPLAUSIBLE_DAYS:
                out["layoff_date"] = None
                flags.append("layoff_date_implausible")
            elif gap < -LATE_NOTICE_DAYS:
                flags.append("late_notice")
        for field in ("city", "workforce_area"):
            out[field] = aliases.get((field, row[field]), row[field])
        if any(out[f] != row[f] for f in ("city", "workforce_area")):
            flags.append("name_standardised")
        out["flags"] = flags
        notices.append(out)

    for row in resolve_updates(notices):
        r, jobs = recon[row["source_year"]], row["jobs"] or 0
        r["kept_rows"] -= 1
        r["kept_jobs"] -= jobs
        r["superseded_rows"] += 1
        r["superseded_jobs"] += jobs
        count("superseded", row)
        excluded.append({"reason": "superseded", **row})
    excluded.sort(key=lambda r: (r["source_year"], r["source_row"]))
    for row in notices:
        for flag in row["flags"]:
            count(flag, row)
        row["flags"] = ";".join(row["flags"])
    notices.sort(key=lambda r: (r["notice_date"], r["job_site"], r["notice_id"]))
    quality = [{"rule": k, "issue": i, "treatment": t, "rows": tally[k][0], "jobs": tally[k][1]} for k, (i, t) in RULES.items()]
    return {"notices": notices, "excluded": excluded, "reconciliation": list(recon.values()), "quality": quality}


FILES = {"notices": NOTICE_FIELDS, "excluded": EXCLUDED_FIELDS, "reconciliation": RECONCILIATION_FIELDS, "quality": QUALITY_FIELDS}


def write_curated(tables: dict[str, list[dict]], folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for name, fields in FILES.items():
        with (folder / f"{name}.csv").open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fields, extrasaction="ignore", lineterminator="\n")
            writer.writeheader()
            writer.writerows(tables[name])

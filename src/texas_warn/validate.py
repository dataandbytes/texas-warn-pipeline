"""Checks on the cleaned tables. Any failure stops the build before the report is written."""
import re

from .clean import IMPLAUSIBLE_DAYS

VARIANT = re.compile(r"^(Ft|Mt|St)\b\.?\s|\bIs\.$|\bCh$", re.I)


def problems(t: dict[str, list[dict]]) -> list[str]:
    notices, bad = t["notices"], []
    ids = [n["notice_id"] for n in notices]
    if len(ids) != len(set(ids)):
        bad.append("notice_id is not unique")
    for r in t["reconciliation"]:
        for unit in ("rows", "jobs"):
            if r[f"file_{unit}"] != r[f"carried_over_{unit}"] + r[f"duplicate_{unit}"] + r[f"superseded_{unit}"] + r[f"kept_{unit}"]:
                bad.append(f"{r['source_year']}: {unit} in the file do not equal kept plus excluded")
    if sum(r["kept_rows"] for r in t["reconciliation"]) != len(notices):
        bad.append("kept rows differ from the notices table")
    if sum(r["kept_jobs"] for r in t["reconciliation"]) != sum(n["jobs"] or 0 for n in notices):
        bad.append("kept jobs differ from the notices table")
    for n in notices:
        if n["notice_date"].year != n["source_year"]:
            bad.append(f"{n['notice_id']}: notice year differs from its file")
        if n["layoff_date"] and abs((n["layoff_date"] - n["notice_date"]).days) > IMPLAUSIBLE_DAYS:
            bad.append(f"{n['notice_id']}: implausible layoff date kept")
    # New spellings of a known city must be added to aliases.csv, not silently shown as a second bar.
    folded = {}
    for city in sorted({n["city"] for n in notices}):
        folded.setdefault(re.sub(r"[^a-z]", "", city.lower()), []).append(city)
        if VARIANT.search(city):
            bad.append(f"city {city!r} looks abbreviated; add it to aliases.csv")
    bad += [f"same city spelled {len(v)} ways: {v}; add to aliases.csv" for v in folded.values() if len(v) > 1]
    return bad

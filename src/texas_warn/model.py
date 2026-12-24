"""The Power BI semantic model, written as TMDL text with the cleaned data embedded row by row.

Embedding keeps the project self-contained (no file paths to repair after cloning) and
one row per line keeps data changes readable in a Git diff.
"""
from datetime import date, timedelta

T = "\t"


def m_value(v) -> str:
    if v is None:
        return "null"
    if isinstance(v, bool):
        raise TypeError("booleans are not used in this model")
    if isinstance(v, int):
        return str(v)
    if isinstance(v, date):
        return f"#date({v.year},{v.month},{v.day})"
    return '"' + v.replace('"', '""').replace("#(", "#(#)(") + '"'


TYPES = {"text": ("string", "Text.Type"), "int": ("int64", "Int64.Type"), "date": ("dateTime", "Date.Type")}


def quote(name: str) -> str:
    return "'" + name.replace("'", "''") + "'"


def table(name, note, columns, rows, extra="") -> str:
    """columns: (name, type, options). Options: key, hidden, sort=<column>."""
    out = [f"/// {note}", f"table {quote(name)}", ""]
    for col, kind, opt in columns:
        out += [f"{T}column {quote(col)}", f"{T*2}dataType: {TYPES[kind][0]}"]
        if opt.get("key"):
            out.append(f"{T*2}isKey")
        if opt.get("hidden"):
            out.append(f"{T*2}isHidden")
        if kind == "date":
            out.append(f"{T*2}formatString: d mmm yyyy")
        if kind == "int":
            out.append(f"{T*2}formatString: {opt.get('format', '#,0')}")
        out += [f"{T*2}summarizeBy: none", f"{T*2}sourceColumn: {col}"]
        if opt.get("sort"):
            out.append(f"{T*2}sortByColumn: {quote(opt['sort'])}")
        out.append("")
    types = ", ".join(f'#"{c}" = {TYPES[k][1]}' for c, k, _ in columns)
    out += [f"{T}partition {quote(name)} = m", f"{T*2}mode: import", f"{T*2}source =", f"{T*4}let", f"{T*4}    Source = #table(type table [{types}], {{"]
    body = ["{" + ", ".join(m_value(v) for v in r) + "}" for r in rows]
    out += [f"{T*4}        {line}{',' if i < len(body) - 1 else ''}" for i, line in enumerate(body)]
    out += [f"{T*4}    }})", f"{T*4}in", f"{T*4}    Source", ""]
    return "\n".join(out) + extra


INT, TXT = "#,0", None
# name, DAX, format, hidden, what it means
MEASURES = [
    ("Jobs", "SUM(Notice[Jobs])", INT, "Jobs named in notices, by notice date."),
    ("Notices", "COUNTROWS(Notice)", INT, "Number of notices, by notice date."),
    ("Data To", "CALCULATE(MAX(Notice[Notice Date]), REMOVEFILTERS())", "d mmm yyyy", "Latest notice date in the data."),
    ("Selected Year", "MAX('Date'[Year])", "0", "Year chosen on the page."),
    ("Year Cutoff", "IF([Selected Year] = YEAR([Data To]), MONTH([Data To]) * 100 + DAY([Data To]), 1231)", "0",
     "Last month and day to compare. The latest year is part complete, so earlier years are cut at the same day."),
    ("Jobs Prior Year", "VAR _y = [Selected Year] VAR _cut = [Year Cutoff] RETURN CALCULATE([Jobs], REMOVEFILTERS('Date'[Year]), 'Date'[Year] = _y - 1, KEEPFILTERS('Date'[Month Day] <= _cut))", INT,
     "Jobs in the year before, up to the same day."),
    ("Jobs Change %", "DIVIDE([Jobs] - [Jobs Prior Year], [Jobs Prior Year])", "+0%;-0%;0%", "Change on the same period of the year before."),
    ("Jobs Change Text", "IF(ISBLANK([Jobs Prior Year]), \"No earlier data\", FORMAT([Jobs Change %], \"+0%;-0%;0%\"))", TXT, "Change, or a note when there is no earlier year."),
    ("Label Change", "\"Jobs vs same period of \" & ([Selected Year] - 1) & IF(ISBLANK([Jobs Prior Year]), \"\", \" (\" & FORMAT([Jobs Prior Year], \"#,0\") & \")\")", TXT, "Label under the change figure."),
    ("Largest Notice Jobs", "MAX(Notice[Jobs])", INT, "Jobs in the largest single notice."),
    ("Label Largest", "VAR _m = [Largest Notice Jobs] VAR _s = CALCULATE(MIN(Notice[Job Site]), Notice[Jobs] = _m) RETURN \"Largest notice: \" & IF(LEN(_s) > 38, LEFT(_s, 36) & UNICHAR(8230), _s)", TXT, "Names the largest notice. Ties show the first site alphabetically."),
    ("Top City Jobs", "VAR _r = RANKX(ALLSELECTED(Location[City]), [Jobs], , DESC, DENSE) RETURN IF(_r <= 10, [Jobs])", INT, "Jobs, for the ten highest cities only."),
    ("Jobs By Basis", "IF(SELECTEDVALUE('Date Basis'[Basis], \"Notice date\") = \"Layoff date\", CALCULATE([Jobs], USERELATIONSHIP(Notice[Layoff Date], 'Date'[Date]), KEEPFILTERS(NOT ISBLANK('Date'[Date]))), [Jobs])", INT, "Jobs placed by notice date or by layoff date, as chosen on the page. Undated layoffs are left out of the second."),
    ("Jobs By Basis Since 2021", "CALCULATE([Jobs By Basis], KEEPFILTERS('Date'[Year] >= 2021))", INT, "As above, leaving out the 2020 COVID spike that would flatten every other month."),
    ("Top Area Jobs", "VAR _r = RANKX(ALLSELECTED(Location[Workforce Area]), [Jobs Since 2021], , DESC, DENSE) RETURN IF(_r <= 8, [Jobs Since 2021])", INT, "Jobs since 2021, for the eight highest workforce areas only."),
    ("Jobs Since 2021", "CALCULATE([Jobs], KEEPFILTERS('Date'[Year] >= 2021))", INT, "Jobs by notice date, 2021 onwards."),
    ("Jobs Without Layoff Date", "CALCULATE([Jobs], ISBLANK(Notice[Layoff Date]))", INT, "Jobs that cannot be placed by layoff date."),
    ("Heat Colour", "VAR _v = [Jobs By Basis] RETURN SWITCH(TRUE(), ISBLANK(_v) || NOT ISINSCOPE('Date'[Month]), \"#FFFFFF\", _v >= 10000, \"#232C66\", _v >= 4000, \"#4A5BD4\", _v >= 2000, \"#A9B2DE\", _v >= 1000, \"#CFD5F5\", \"#ECEFFB\")", TXT, "Cell colour in the month table."),
    ("Heat Text Colour", "IF(ISINSCOPE('Date'[Month]) && [Jobs By Basis] >= 4000, \"#FFFFFF\", \"#171B34\")", TXT, "Readable text on the cell colour."),
    ("Title Overview", "\"Texas layoff notices, \" & [Selected Year] & IF([Selected Year] = YEAR([Data To]), \" to \" & FORMAT([Data To], \"d mmmm\"), \"\")", TXT, ""),
    ("Title Months", "\"Jobs by month, \" & [Selected Year] & IF(ISBLANK([Jobs Prior Year]), \"\", \" against \" & ([Selected Year] - 1))", TXT, ""),
    ("Sub Months", "IF([Selected Year] = YEAR([Data To]), \"Both years stop at \" & FORMAT([Data To], \"d mmmm\") & \", so the comparison is like for like\", \"By notice date\")", TXT, ""),
    ("Title Cities", "VAR _c = TOPN(1, ALLSELECTED(Location[City]), [Jobs], DESC, Location[City], ASC) VAR _s = DIVIDE(CALCULATE([Jobs], _c), [Jobs]) RETURN MAXX(_c, Location[City]) & \" has the most jobs affected (\" & FORMAT(_s, \"0%\") & \")\"", TXT, ""),
    ("Title Basis Years", "\"Jobs by year of \" & LOWER(SELECTEDVALUE('Date Basis'[Basis], \"Notice date\"))", TXT, ""),
    ("Title Basis Months", "\"Jobs by month of \" & LOWER(SELECTEDVALUE('Date Basis'[Basis], \"Notice date\")) & \", 2021 onwards\"", TXT, ""),
    ("Sub Basis", "IF(SELECTEDVALUE('Date Basis'[Basis], \"Notice date\") = \"Layoff date\", \"Includes planned future layoffs. Leaves out \" & FORMAT([Jobs Without Layoff Date], \"#,0\") & \" jobs with no usable layoff date\", \"When the notice was filed. \" & YEAR([Data To]) & \" runs to \" & FORMAT([Data To], \"d mmmm\"))", TXT, ""),
    ("Check Rows", "IF(SUM(Reconciliation[Kept Rows]) = COUNTROWS(Notice) && SUM(Reconciliation[Rows In File]) = SUM(Reconciliation[Repeated Rows]) + SUM(Reconciliation[Duplicate Rows]) + SUM(Reconciliation[Superseded Rows]) + SUM(Reconciliation[Kept Rows]), \"● Every row in the state files is kept or explained\", \"▼ Rows do not reconcile\")", TXT, ""),
    ("Check Jobs", "IF(SUM(Reconciliation[Kept Jobs]) = [Jobs] && SUM(Reconciliation[Jobs In File]) = SUM(Reconciliation[Repeated Jobs]) + SUM(Reconciliation[Duplicate Jobs]) + SUM(Reconciliation[Superseded Jobs]) + SUM(Reconciliation[Kept Jobs]), \"● Every job in the state files is kept or explained\", \"▼ Jobs do not reconcile\")", TXT, ""),
    ("Check Years", "IF(SUMX(ALL('Date'[Year]), [Jobs]) = CALCULATE([Jobs], ALL('Date')), \"● Years add up to the total by notice date\", \"▼ Years do not add up by notice date\")", TXT, ""),
    ("Check Layoff Dates", "IF(CALCULATE(SUMX(VALUES('Date'[Year]), [Jobs]), USERELATIONSHIP(Notice[Layoff Date], 'Date'[Date]), NOT ISBLANK('Date'[Date])) + [Jobs Without Layoff Date] = [Jobs], \"● Dated plus undated layoffs equal the total\", \"▼ Layoff dates do not add up\")", TXT, ""),
]


def measures_table() -> str:
    out = ["/// All report measures.", "table _Measures", ""]
    for name, dax, fmt, note in MEASURES:
        if note:
            out.append(f"{T}/// {note}")
        out.append(f"{T}measure {quote(name)} = {dax}")
        if fmt:
            out.append(f"{T*2}formatString: {fmt}")
        out.append("")
    out += [f"{T}column Placeholder", f"{T*2}dataType: string", f"{T*2}isHidden", f"{T*2}summarizeBy: none", f"{T*2}sourceColumn: Placeholder", "",
            f"{T}partition _Measures = m", f"{T*2}mode: import", f"{T*2}source = #table(type table [Placeholder = text], {{{{\"\"}}}})", ""]
    return "\n".join(out)


def calendar(notices) -> list[tuple]:
    used = [n[f] for n in notices for f in ("notice_date", "layoff_date") if n[f]]
    day, end, out = date(min(used).year, 1, 1), date(max(used).year, 12, 31), []
    names = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()  # not strftime: that depends on the PC's language
    while day <= end:
        out.append((day, day.year, day.month, names[day.month - 1], day.replace(day=1), day.month * 100 + day.day))
        day += timedelta(days=1)
    return out


def files(t: dict, name: str) -> dict[str, str]:
    """Relative path -> text for the semantic model's definition folder."""
    notices = t["notices"]
    places = sorted({(n["city"], n["county"], n["workforce_area"]) for n in notices})
    key = {p: i for i, p in enumerate(places, 1)}
    plain = {"format": "0"}
    tables = {
        "Notice": table("Notice", "One row per notice kept after cleaning.",
            [("Notice ID", "text", {"key": True}), ("Notice Date", "date", {}), ("Layoff Date", "date", {}), ("Location Key", "int", {"hidden": True, **plain}),
             ("Job Site", "text", {}), ("Jobs", "int", {}), ("Flags", "text", {}), ("Source Year", "int", {"hidden": True, **plain}), ("Source Row", "int", plain)],
            [(n["notice_id"], n["notice_date"], n["layoff_date"], key[n["city"], n["county"], n["workforce_area"]], n["job_site"], n["jobs"], n["flags"], n["source_year"], n["source_row"]) for n in notices]),
        "Date": table("Date", "One row per day, covering every notice and layoff date.",
            [("Date", "date", {"key": True}), ("Year", "int", plain), ("Month Number", "int", {"hidden": True, **plain}), ("Month", "text", {"sort": "Month Number"}), ("Month Start", "date", {}), ("Month Day", "int", {"hidden": True, **plain})],
            calendar(notices)),
        "Location": table("Location", "City, county and workforce area as named in the notices.",
            [("Location Key", "int", {"key": True, "hidden": True, **plain}), ("City", "text", {}), ("County", "text", {}), ("Workforce Area", "text", {})],
            [(i, *p) for p, i in key.items()]),
        "Date Basis": table("Date Basis", "Switch on the Trends page.", [("Basis", "text", {"key": True, "sort": "Order"}), ("Order", "int", {"hidden": True, **plain})], [("Notice date", 1), ("Layoff date", 2)]),
        "Reconciliation": table("Reconciliation", "Rows and jobs in each state file, and what happened to them.",
            [("Source Year", "int", {"key": True, **plain}), *((c, "int", {}) for c in ("Rows In File", "Repeated Rows", "Duplicate Rows", "Superseded Rows", "Kept Rows", "Jobs In File", "Repeated Jobs", "Duplicate Jobs", "Superseded Jobs", "Kept Jobs"))],
            [tuple(r.values()) for r in t["reconciliation"]]),
        "Data Quality": table("Data Quality", "Each cleaning rule and how many rows it touched.",
            [("Rule No", "int", {"key": True, "hidden": True, **plain}), ("Issue", "text", {"sort": "Rule No"}), ("Treatment", "text", {}), ("Rows", "int", {}), ("Jobs Involved", "int", {})],
            [(i, q["issue"], q["treatment"], q["rows"], q["jobs"]) for i, q in enumerate(t["quality"], 1)]),
        "_Measures": measures_table(),
    }
    refs = "\n".join(f"ref table {quote(n)}" for n in sorted(tables))
    out = {f"tables/{n}.tmdl": s for n, s in tables.items()}
    out["database.tmdl"] = "database\n\tcompatibilityLevel: 1600\n"
    out["model.tmdl"] = ("model Model\n\tculture: en-US\n\tdefaultPowerBIDataSourceVersion: powerBI_V3\n\tdiscourageImplicitMeasures\n\tsourceQueryCulture: en-US\n\n"
                         f"\tannotation __PBI_TimeIntelligenceEnabled = 0\n\n{refs}\n")
    # 'Layoff date' is inactive: only measures that place jobs by layoff date switch it on.
    out["relationships.tmdl"] = (
        "relationship 'Notice date'\n\tfromColumn: Notice.'Notice Date'\n\ttoColumn: Date.Date\n\n"
        "relationship 'Layoff date'\n\tisActive: false\n\tfromColumn: Notice.'Layoff Date'\n\ttoColumn: Date.Date\n\n"
        "relationship Location\n\tfromColumn: Notice.'Location Key'\n\ttoColumn: Location.'Location Key'\n\n"
        "relationship 'Source file'\n\tfromColumn: Notice.'Source Year'\n\ttoColumn: Reconciliation.'Source Year'\n")
    return out

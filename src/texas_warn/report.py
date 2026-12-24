"""The Power BI project: three pages, theme and model, generated as text files."""
import hashlib
import json
import statistics
import uuid
from datetime import date
from pathlib import Path

from . import model

NAME = "TexasWARN"
STAMP = ".build-stamp.json"
ASSETS = Path(__file__).parent / "assets"
SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/"
DEF = SCHEMA + "item/report/definition/"

# The palette of my finance report, with the same roles: navy = actual, grey = comparison, indigo = controls.
INK, MUTE, PAGE, LINE, GRID, WHITE = "#171B34", "#5C6378", "#F5F6FA", "#E2E5EE", "#EAECF3", "#FFFFFF"
NOW, BEFORE, ACCENT, SOFT, TOTAL = "#232C66", "#959DB3", "#4B5CD5", "#CFD5F5", "#E9ECFA"
BAND, BAND_TEXT, BAND_ACTIVE = "#161B3D", "#C9CFF0", "#8F9BF0"  # dark navigation band
SERIES, GOOD, GOOD_TEXT, BAD = "#4A5BD4", "#0089A0", "#007085", "#D1432F"
SANS, SEMI = "Segoe UI", "Segoe UI Semibold"
MONTHS = "January February March April May June July August September October November December".split()
W, H, M = 1280, 720, 24


class EditedError(Exception):
    """Report files were edited since the last build."""


def uid(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:20]


# ---------------------------------------------------------------- encoders
def lit(v):
    if isinstance(v, dict):
        return v
    if isinstance(v, bool):
        s = "true" if v else "false"
    elif isinstance(v, (int, float)):
        s = f"{v}D"
    elif v.startswith("#") and len(v) == 7:
        return {"solid": {"color": {"expr": {"Literal": {"Value": f"'{v}'"}}}}}
    else:
        s = "'" + v.replace("'", "''") + "'"
    return {"expr": {"Literal": {"Value": s}}}


def whole(n):
    return {"expr": {"Literal": {"Value": f"{n}L"}}}


def props(selector=None, **k):
    out = {"properties": {a: lit(b) for a, b in k.items()}}
    if selector:
        out["selector"] = {"id": selector}
    return out


def series(ref, **k):
    return {**props(**k), "selector": {"metadata": ref}}


def field(f):
    """'Measure name' or ('Table', 'Column')."""
    if isinstance(f, tuple):
        return {"Column": {"Expression": {"SourceRef": {"Entity": f[0]}}, "Property": f[1]}}
    return {"Measure": {"Expression": {"SourceRef": {"Entity": "_Measures"}}, "Property": f}}


def ref(f):
    return ".".join(f) if isinstance(f, tuple) else f"_Measures.{f}"


def dynamic(measure):
    return {"expr": field(measure)}


def projection(f):
    f, label = f if isinstance(f, list) else (f, None)
    out = {"field": field(f), "queryRef": ref(f), "nativeQueryRef": f[1] if isinstance(f, tuple) else f}
    if label:
        out["displayName"] = label
    return out


def by_row(kind, column, measure):
    return {"properties": {kind: {"solid": {"color": dynamic(measure)}}},
            "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}], "metadata": column}}


BARE = {"background": [props(show=False)], "border": [props(show=False)], "dropShadow": [props(show=False)],
        "padding": [props(top=0, bottom=0, left=0, right=0)], "title": [props(show=False)], "visualHeader": [props(show=False)]}


def alt(text):
    return {"general": [props(altText=text)]}


def panel(title, sub, description):
    out = {"background": [props(show=True, color=WHITE, transparency=0)], "border": [props(show=True, color=LINE, radius=6)],
           "padding": [props(top=10, bottom=8, left=14, right=14)],
           "title": [props(show=True, text=title, fontFamily=SEMI, fontSize=12, bold=True, fontColor=INK, titleWrap=False)], "visualHeader": [props(show=False)]}
    if sub:
        out["subTitle"] = [props(show=True, text=sub, fontFamily=SANS, fontSize=9, fontColor=MUTE)]
    return out | alt(description)


# ---------------------------------------------------------------- pages
class Page:
    names = ("Overview", "Trends", "Data & method")

    def __init__(self, name):
        self.name, self.id, self.visuals = name, uid("page" + name), []

    def add(self, key, kind, box, roles=None, objects=None, container=None, sort=None, created=None, extra=None):
        i = len(self.visuals)
        v = {"visualType": kind}
        if roles:
            state = {r: {"projections": [projection(f) for f in fs]} for r, fs in roles.items()}
            if "Category" in state:
                state["Category"]["projections"][0]["active"] = True
            v["query"] = {"queryState": state}
            if sort:
                v["query"]["sortDefinition"] = {"sort": [{"field": field(sort[0]), "direction": sort[1]}], "isDefaultSort": False}
        v["objects"] = objects or {}
        v["visualContainerObjects"] = container or dict(BARE)
        v.update(extra or {})
        v["drillFilterOtherVisuals"] = True
        x, y, w, h = box
        out = {"$schema": DEF + "visualContainer/2.9.0/schema.json", "name": uid(self.name + key),
               "position": {"x": x, "y": y, "z": 1000 + i * 10, "height": h, "width": w, "tabOrder": 1000 + i * 10}, "visual": v}
        if created:
            out["howCreated"] = created
        self.visuals.append(out)

    def text(self, key, box, value, size=10, color=INK, font=SANS):
        paragraphs = [{"textRuns": [{"value": line, "textStyle": {"fontFamily": font, "fontSize": f"{size}pt", "color": color}}]} for line in value.split("\n")]
        self.add(key, "textbox", box, objects={"general": [{"properties": {"paragraphs": paragraphs}}]})

    def value(self, key, box, measure, size, color=INK, font=SEMI):
        """One measure shown as plain text."""
        self.add(key, "cardVisual", box, {"Data": [measure]}, {
            "value": [props("default", show=True, fontSize=size, fontFamily=font, fontColor=color, horizontalAlignment="left", labelDisplayUnits="1")],
            "label": [props("default", show=False)], "layout": [props("default", paddingUniform=whole(0))],
            "padding": [props("default", paddingIndividual=False, paddingUniform=whole(0))], "outline": [props("default", show=False)],
            "fillCustom": [props("default", show=False, transparency=100)], "accentBar": [props("default", show=False)]}, BARE | alt(measure))

    def kpi(self, key, box, measure, label):
        """A white tile: a figure with its label below. The label may be text or a measure."""
        x, y, w, h = box
        self.add(key + "tile", "textbox", box, objects={"general": [{"properties": {"paragraphs": [{"textRuns": [{"value": ""}]}]}}]},
                 container=BARE | {"background": [props(show=True, color=WHITE, transparency=0)], "border": [props(show=True, color=LINE, radius=6)]})
        self.value(key, (x + 14, y + 8, w - 28, 42), measure, 22, INK)
        if label.startswith("Label "):
            self.value(key + "label", (x + 14, y + 52, w - 20, 24), label, 9.5, MUTE, SANS)
        else:
            self.text(key + "label", (x + 14, y + 57, w - 20, 24), label, 9.5, MUTE)

    def header(self, title, subtitle):
        self.add("band", "shape", (0, 0, W, 74), objects={"shape": [props(tileShape="rectangle")], "fill": [props("default", fillColor=BAND, transparency=0)],
                                                         "outline": [props(show=False)]})
        if title.startswith("Title "):
            self.value("title", (M, 2, 720, 36), title, 18, WHITE)
        else:
            self.text("title", (M, 5, 720, 38), title, 18, WHITE, SEMI)
        self.text("subtitle", (M, 44, 760, 26), subtitle, 10, BAND_TEXT)
        for i, name in enumerate(self.names):
            here = name == self.name
            label = props("default", fontColor=WHITE, fontSize=10, fontFamily=SEMI if here else SANS, horizontalAlignment="center",
                          verticalAlignment="middle", text=name, leftMargin=whole(4), rightMargin=whole(4), topMargin=whole(0), bottomMargin=whole(0))
            self.add("nav" + name, "actionButton", (W - M - 3 * 128 + i * 128 + 4, 20, 124, 34), objects={
                "text": [props(show=True), label], "icon": [props(show=False)],
                "fill": [props(show=True), props("default", fillColor=BAND_ACTIVE, transparency=62 if here else 100), props("hover", fillColor=BAND_ACTIVE, transparency=62 if here else 80)],
                "outline": [props(show=False)],
                "shape": [props(tileShape="rectangleRounded", roundEdge=whole(6))]},
                container={k: BARE[k] for k in ("background", "border", "padding", "title")} | {"visualLink": [props(show=True, type="PageNavigation", navigationSection=uid("page" + name), tooltip="Go to " + name)]},
                created="InsertVisualButton")

    def tiles(self, key, box, column, count, default, number=False):
        """A row of buttons that filters the page; exactly one is always chosen."""
        value = f"{default}L" if number else f"'{default}'"
        where = {"Version": 2, "From": [{"Name": "t", "Entity": column[0], "Type": 0}], "Where": [{"Condition": {"In": {
            "Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "t"}}, "Property": column[1]}}], "Values": [[{"Literal": {"Value": value}}]]}}}]}
        self.add(key, "advancedSlicerVisual", box, {"Values": [column]}, {
            "layout": [props(rowCount=whole(1), columnCount=whole(count), cellPadding=whole(6))],
            "shapeCustomRectangle": [props(tileShape="rectangleRoundedByPixel", rectangleRoundedCurve=whole(5))],
            "selection": [props(singleSelect=True, strictSingleSelect=True)],
            "value": [props("default", show=True, fontFamily=SANS, fontSize=10, fontColor=INK, horizontalAlignment="center"), props("selection:selected", fontColor=WHITE, bold=True)],
            "fillCustom": [props("default", show=True, fillColor=WHITE, transparency=0), props("interaction:hover", fillColor=SOFT, transparency=0), props("selection:selected", fillColor=ACCENT, transparency=0)],
            "outline": [props("default", show=True, lineColor=LINE, weight=1), props("selection:selected", show=False)],
            "general": [{"properties": {"filter": {"filter": where}}}]}, BARE | alt(column[1] + " switch"))

    def dropdown(self, key, box, column, label):
        self.add(key, "slicer", box, {"Values": [column]}, {
            "data": [props(mode="Dropdown")], "general": [props(orientation=0)], "selection": [props(singleSelect=False, selectAllCheckboxEnabled=True)],
            "header": [props(show=False)],
            "items": [props(fontFamily=SANS, textSize=10, fontColor=INK, background=WHITE)]}, BARE | alt(label + " filter"))

    def chart(self, key, kind, box, title, sub, category, values, description, sort=None, labels=True, axis=False, colors=(NOW,), legend=False, roles=None, extra=None):
        horizontal = "bar" in kind.lower()
        objects = {
            "categoryAxis": [props(show=True, fontSize=9, fontFamily=SANS, labelColor=MUTE, showAxisTitle=False, gridlineShow=False)],
            "valueAxis": [props(show=axis, fontSize=9, fontFamily=SANS, labelColor=MUTE, showAxisTitle=False, gridlineShow=axis, gridlineColor=GRID, labelDisplayUnits="1", start=0)],
            "legend": [props(show=legend, position="Top", fontSize=9, fontFamily=SANS, labelColor=MUTE, showTitle=False)],
            "labels": [props(show=labels, fontSize=9, fontFamily=SANS, color=INK, labelDisplayUnits="1")],
            "dataPoint": ([props(defaultColor=colors[0])] if len(values) == 1 else []) + [series(ref(v[0] if isinstance(v, list) else v), fill=c) for v, c in zip(values, colors)]}
        if horizontal:
            objects["categoryAxis"][0]["properties"]["innerPadding"] = lit(25)
        objects.update(extra or {})
        self.add(key, kind, box, roles or {"Category": [category], "Y": values}, objects, panel(title, sub, description), sort=sort)

    def table(self, key, box, title, sub, values, description, sort=None, total=False, widths=(), kind="tableEx", roles=None, cells=(), size=9.5, pad=3):
        objects = {
            "grid": [props(gridVertical=False, gridHorizontal=True, gridHorizontalColor=GRID, rowPadding=pad, textSize=size, outlineColor=LINE)],
            "columnHeaders": [props(fontFamily=SEMI, fontSize=size, fontColor=MUTE, backColor=WHITE, autoSizeColumnWidth=not widths, wordWrap=True)],
            "values": [props(fontFamily=SANS, fontSize=size, fontColorPrimary=INK, fontColorSecondary=INK, backColorPrimary=WHITE, backColorSecondary=WHITE), *cells],
            "total": [props(totals=total, fontFamily=SEMI, fontSize=size, fontColor=INK, backColor=TOTAL)]}
        if widths:
            objects["columnWidth"] = [series(ref(f[0] if isinstance(f, list) else f), value=w) for f, w in zip(values, widths)]
        if kind == "pivotTable":
            objects["rowHeaders"] = [props(fontFamily=SANS, fontSize=size, fontColor=INK, backColor=WHITE, showExpandCollapseButtons=False)]
            objects["subTotals"] = [props(rowSubtotals=False, columnSubtotals=True)]
            objects["columnHeaders"][0]["properties"]["columnAdjustment"] = lit("growToFit")
            objects.pop("total")
        self.add(key, kind, box, roles or {"Values": values}, objects, panel(title, sub, description) | {"stylePreset": [props(name="None")]}, sort=sort)


def pages(t, retrieved, year=None, basis="Notice date") -> list[Page]:
    """year and basis are the starting positions of the two switches."""
    latest = max(n["notice_date"] for n in t["notices"])
    years = [r["source_year"] for r in t["reconciliation"]]
    gaps = [(n["layoff_date"] - n["notice_date"]).days for n in t["notices"] if n["layoff_date"] and n["notice_date"].year >= 2021]
    lead = int(statistics.median(gaps))
    fetched = date.fromisoformat(retrieved)
    month = lambda d: MONTHS[d.month - 1]
    day = lambda d: f"{d.day} {month(d)} {d.year}"

    p1 = Page("Overview")
    p1.header("Title Overview", "Jobs named in notices employers filed under the WARN Act. Announced, not confirmed, layoffs.")
    p1.tiles("year", (M, 84, 620, 36), ("Date", "Year"), len(years), year or latest.year, number=True)
    p1.visuals[-1]["filterConfig"] = {"filters": [{"name": uid("yearfilter"), "field": field(("Date", "Year")), "type": "Categorical", "filter": {
        "Version": 2, "From": [{"Name": "d", "Entity": "Date", "Type": 0}], "Where": [{"Condition": {"In": {
            "Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "d"}}, "Property": "Year"}}], "Values": [[{"Literal": {"Value": f"{y}L"}}] for y in years]}}}]}}]}
    p1.text("arealabel", (846, 91, 106, 26), "Workforce area", 9.5, MUTE)
    p1.dropdown("area", (956, 78, 300, 48), ("Location", "Workforce Area"), "Workforce area")
    gap, kw = 12, (W - 2 * M - 36) / 4
    for i, (m, label) in enumerate((("Jobs", "Jobs affected"), ("Jobs Change Text", "Label Change"), ("Notices", "Notices filed"), ("Largest Notice Jobs", "Label Largest"))):
        p1.kpi(m, (M + i * (kw + gap), 132, kw, 84), m, label)
    p1.chart("months", "clusteredColumnChart", (M, 228, 776, 236), dynamic("Title Months"), dynamic("Sub Months"), ("Date", "Month"),
             [["Jobs Prior Year", "Year before"], ["Jobs", "Selected year"]], "Jobs by month, selected year against the year before",
             sort=(("Date", "Month"), "Ascending"), axis=True, labels=False, legend=True, colors=(BEFORE, NOW))
    p1.chart("cities", "clusteredBarChart", (812, 228, 444, 468), dynamic("Title Cities"), "Ten highest cities, jobs by notice date", ("Location", "City"), ["Top City Jobs"],
             "Ten cities with the most jobs affected", sort=("Top City Jobs", "Descending"))
    p1.table("largest", (M, 476, 776, 220), "Notices, largest first", None,
             [[("Notice", "Job Site"), "Job site"], ("Location", "City"), [("Notice", "Notice Date"), "Notice date"], [("Notice", "Layoff Date"), "Layoff date"], "Jobs"],
             "Every notice in the selected year, largest first", sort=("Jobs", "Descending"), widths=(330, 130, 95, 95, 60))

    p2 = Page("Trends")
    p2.header(f"Notices since {years[0]}, and when the layoffs fall", f"Since 2021 the typical notice came {lead} days before the layoff. Choose which date the charts use.")
    p2.tiles("basis", (M, 84, 300, 36), ("Date Basis", "Basis"), 2, basis)
    p2.chart("monthly", "clusteredColumnChart", (M, 132, W - 2 * M, 212), dynamic("Title Basis Months"), dynamic("Sub Basis"), ("Date", "Month Start"), [["Jobs By Basis Since 2021", "Jobs"]],
             "Jobs by month since 2021", axis=True, labels=False, sort=(("Date", "Month Start"), "Ascending"))
    p2.table("heat", (M, 356, 776, 340), "Jobs by year and month", "Darker means more jobs. The 2020 peak is the first COVID wave", ["Jobs By Basis"], "Jobs by year and month",
             kind="pivotTable", roles={"Rows": [("Date", "Year")], "Columns": [("Date", "Month")], "Values": [["Jobs By Basis", "Jobs"]]},
             cells=[by_row("backColor", ref("Jobs By Basis"), "Heat Colour"), by_row("fontColor", ref("Jobs By Basis"), "Heat Text Colour")], pad=3, size=9)
    p2.chart("areas", "clusteredBarChart", (812, 356, 444, 340), "Where the jobs are, 2021 onwards", "Eight highest workforce areas, by notice date", ("Location", "Workforce Area"), ["Top Area Jobs"],
             "Eight workforce areas with the most jobs affected since 2021", sort=("Top Area Jobs", "Descending"))

    repeated = sum(r["carried_over_jobs"] for r in t["reconciliation"])
    p3 = Page("Data & method")
    p3.header("Can you trust these numbers?", f"Source: Texas Workforce Commission. Files saved {day(fetched)}; notices to {day(latest)}.")
    r = lambda c: ("Reconciliation", c)
    p3.table("recon", (M, 84, 776, 278), "From the state's files to this report", f"Adding the files together would count {repeated:,} jobs twice",
             [[r("Source Year"), "File"], [r("Rows In File"), "Rows in file"], [r("Repeated Rows"), "Repeated rows"], [r("Duplicate Rows"), "Duplicates"], [r("Superseded Rows"), "Replaced by update"], [r("Kept Rows"), "Rows kept"],
              [r("Jobs In File"), "Jobs in file"], [r("Kept Jobs"), "Jobs kept"]],
             "Rows and jobs in each state file, removed and kept", sort=(r("Source Year"), "Ascending"), widths=(55, 90, 105, 80, 130, 80, 85, 80))
    p3.table("rules", (M, 374, 776, 322), "What was wrong in the source, and what was done", None,
             [[("Data Quality", "Issue"), "Issue"], ("Data Quality", "Treatment"), [("Data Quality", "Rows"), "Rows"], [("Data Quality", "Jobs Involved"), "Jobs"]],
             "Cleaning rules and the rows they touched", sort=(("Data Quality", "Issue"), "Ascending"), widths=(300, 290, 55, 65), pad=3)
    p3.text("checkhead", (820, 84, 436, 30), "Does it add up?", 12, INK, SEMI)
    for i, m in enumerate(("Check Rows", "Check Jobs", "Check Years", "Check Layoff Dates")):
        p3.value(m, (820, 118 + i * 30, 436, 28), m, 10.5, GOOD_TEXT, SANS)
    p3.text("readhead", (820, 256, 436, 30), "How to read this report", 12, INK, SEMI)
    p3.text("read", (820, 290, 436, 400),
            "A notice is a plan. Employers can cancel, delay or change a layoff after filing, and the state files do not say which did.\n \n"
            "Not every layoff is here. The WARN Act mainly covers employers with 100 or more workers, so smaller cuts are missing.\n \n"
            "One employer can file many notices. Names are shown as filed, one per job site, and are not combined into parent companies.\n \n"
            f"The latest year is incomplete. {latest.year} stops at {latest.day} {month(latest)}, and is compared with the same days of {latest.year - 1}.\n \n"
            "The saved state files are in the project, with a fingerprint for each. Rebuilding from them gives exactly this report.", 10, INK)
    return [p1, p2, p3]


# ---------------------------------------------------------------- expected answers
def expected(t) -> list[dict]:
    """The same figures worked out in Python. scripts/verify.ps1 asks Power BI for them and compares."""
    ns, out = t["notices"], []
    jobs = lambda rows: sum(n["jobs"] or 0 for n in rows)
    add = lambda name, dax, value: out.append({"name": name, "dax": dax, "expected": value})
    add("Total jobs", "[Jobs]", jobs(ns))
    add("Total notices", "[Notices]", len(ns))
    last = max(n["notice_date"] for n in ns)
    years = sorted({n["notice_date"].year for n in ns} | {n["layoff_date"].year for n in ns if n["layoff_date"]})
    for y in years:
        mine = [n for n in ns if n["notice_date"].year == y]
        if mine:
            cut = (last.month, last.day) if y == last.year else (12, 31)
            before = jobs(n for n in ns if n["notice_date"].year == y - 1 and (n["notice_date"].month, n["notice_date"].day) <= cut)
            add(f"{y} jobs by notice date", f"CALCULATE([Jobs], 'Date'[Year] = {y})", jobs(mine))
            add(f"{y} notices", f"CALCULATE([Notices], 'Date'[Year] = {y})", len(mine))
            add(f"{y} jobs, year before to same day", f"CALCULATE([Jobs Prior Year], 'Date'[Year] = {y}) + 0", before)
        add(f"{y} jobs by layoff date", f"CALCULATE([Jobs By Basis], 'Date'[Year] = {y}, 'Date Basis'[Basis] = \"Layoff date\") + 0",
            jobs(n for n in ns if n["layoff_date"] and n["layoff_date"].year == y))
    add("All jobs by layoff date", "CALCULATE([Jobs By Basis], 'Date Basis'[Basis] = \"Layoff date\")", jobs(n for n in ns if n["layoff_date"]))
    for city in ("Fort Worth", "Corpus Christi", "Houston"):
        add(f"{city} jobs", f"CALCULATE([Jobs], Location[City] = \"{city}\")", jobs(n for n in ns if n["city"] == city))
    return out


# ---------------------------------------------------------------- files
def generated(folder: Path) -> list[Path]:
    """Every file the build owns. Desktop's own cache (.pbi) is not one of them."""
    if not folder.exists():
        return []
    # Sorted as text: Windows sorts paths ignoring case and Linux does not.
    return sorted((p for p in folder.rglob("*") if p.is_file() and ".pbi" not in p.relative_to(folder).parts), key=lambda p: p.as_posix())


def fingerprints(folder: Path) -> dict[str, str]:
    return {p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
            for p in generated(folder) if p.name != STAMP}


def guard(folder: Path, force: bool) -> None:
    """Refuse to overwrite work done in Power BI Desktop since the last build."""
    now = fingerprints(folder)
    if not now or force:
        return
    stamp = folder / STAMP
    old = json.loads(stamp.read_text(encoding="utf-8")) if stamp.exists() else {}
    changed = sorted(k for k in now.keys() | old.keys() if now.get(k) != old.get(k))
    if changed:
        raise EditedError("report files were edited since the last build and would be lost:\n  " + "\n  ".join(changed[:10])
                          + f"\n({len(changed)} files) Move the change into src/texas_warn, or use --force to discard it.")


def write(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = value if isinstance(value, str) else json.dumps(value, indent=2, ensure_ascii=False) + "\n"
    path.write_text(text, encoding="utf-8", newline="\n")


def theme() -> dict:
    color = lambda h: {"solid": {"color": h}}
    show = lambda **k: [{"show": True, **k}]
    fit = {"*": {"columnHeaders": [{"autoSizeColumnWidth": True, "columnAdjustment": "growToFit"}]}}
    return {"name": "Texas WARN", "dataColors": [SERIES, "#C9761B", "#A8439A", BAD, "#2F8F4E", "#8A6D3B", BAND, "#8A5A00"],
            "good": GOOD, "neutral": "#C9761B", "bad": BAD, "maximum": NOW, "center": BAND_ACTIVE, "minimum": TOTAL, "null": "#C9CDDA",
            "foreground": INK, "foregroundNeutralSecondary": MUTE, "foregroundNeutralTertiary": BEFORE, "background": WHITE, "backgroundLight": PAGE,
            "backgroundNeutral": LINE, "tableAccent": SERIES, "hyperlink": SERIES, "visitedHyperlink": "#2F8F4E",
            "textClasses": {"callout": {"fontFace": SEMI, "fontSize": 22, "color": INK}, "title": {"fontFace": SEMI, "fontSize": 12, "color": INK},
                            "header": {"fontFace": SEMI, "fontSize": 11, "color": INK}, "label": {"fontFace": SANS, "fontSize": 9, "color": MUTE}},
            "visualStyles": {"*": {"*": {"background": show(color=color(WHITE), transparency=0), "border": show(color=color(LINE), radius=6),
                                         "dropShadow": [{"show": False}], "visualHeader": [{"show": False}]}},
                             "page": {"*": {"background": [{"color": color(PAGE), "transparency": 0}], "outspace": [{"color": color(PAGE), "transparency": 0}]}},
                             "tableEx": fit, "pivotTable": fit}}


def platform(kind: str) -> dict:
    return {"$schema": SCHEMA + "gitIntegration/platformProperties/2.0.0/schema.json", "metadata": {"type": kind, "displayName": NAME},
            "config": {"version": "2.0", "logicalId": str(uuid.uuid5(uuid.NAMESPACE_URL, f"texas-warn-pipeline/{kind}"))}}


def build(t: dict, retrieved: str, folder: Path, **switches) -> None:
    """Write the whole project into an empty folder."""
    rep, sem = folder / f"{NAME}.Report", folder / f"{NAME}.SemanticModel"
    write(folder / f"{NAME}.pbip", {"$schema": SCHEMA + "pbip/pbipProperties/1.0.0/schema.json", "version": "1.0",
                                    "artifacts": [{"report": {"path": f"{NAME}.Report"}}], "settings": {"enableAutoRecovery": True}})
    write(sem / ".platform", platform("SemanticModel"))
    write(sem / "definition.pbism", {"$schema": SCHEMA + "item/semanticModel/definitionProperties/1.0.0/schema.json", "version": "4.2", "settings": {}})
    for path, text in model.files(t, NAME).items():
        write(sem / "definition" / path, text)

    write(rep / ".platform", platform("Report"))
    write(rep / "definition.pbir", {"$schema": SCHEMA + "item/report/definitionProperties/2.0.0/schema.json", "version": "4.0",
                                    "datasetReference": {"byPath": {"path": f"../{NAME}.SemanticModel"}}})
    d = rep / "definition"
    write(d / "version.json", {"$schema": DEF + "versionMetadata/1.0.0/schema.json", "version": "2.0.0"})
    ps = pages(t, retrieved, **switches)
    for p in ps:
        write(d / "pages" / p.id / "page.json", {"$schema": DEF + "page/2.1.0/schema.json", "name": p.id, "displayName": p.name, "displayOption": "FitToPage", "height": H, "width": W,
                                                 "objects": {k: [props(color=PAGE, transparency=0)] for k in ("background", "outspace")}})
        for v in p.visuals:
            write(d / "pages" / p.id / "visuals" / v["name"] / "visual.json", v)
    write(d / "pages" / "pages.json", {"$schema": DEF + "pagesMetadata/1.1.0/schema.json", "pageOrder": [p.id for p in ps], "activePageName": ps[0].id})

    base = "Fluent2-CY26SU10"
    write(rep / "StaticResources" / "SharedResources" / "BaseThemes" / f"{base}.json", (ASSETS / f"{base}.json").read_text(encoding="utf-8"))
    # Desktop caches themes by file name, so the name changes when, and only when, the content does.
    look = theme()
    file = f"TexasWarn-{uid(json.dumps(look))[:8]}.json"
    look["name"] = file
    write(rep / "StaticResources" / "RegisteredResources" / file, look)
    version = {"visual": "2.11.0", "report": "3.4.0", "page": "2.3.1"}
    write(d / "report.json", {
        "$schema": DEF + "report/3.3.0/schema.json",
        "themeCollection": {"baseTheme": {"name": base, "reportVersionAtImport": version, "type": "SharedResources"},
                            "customTheme": {"name": file, "reportVersionAtImport": version, "type": "RegisteredResources"}},
        "objects": {"outspacePane": [props(expanded=False, visible=False)]},
        "resourcePackages": [
            {"name": "SharedResources", "type": "SharedResources", "items": [{"name": base, "path": f"BaseThemes/{base}.json", "type": "BaseTheme"}]},
            {"name": "RegisteredResources", "type": "RegisteredResources", "items": [{"name": file, "path": file, "type": "CustomTheme"}]}],
        "settings": {"useStylableVisualContainerHeader": True, "exportDataMode": "AllowSummarized", "defaultDrillFilterOtherVisuals": True,
                     "allowChangeFilterTypes": True, "useEnhancedTooltips": True, "useDefaultAggregateDisplayName": True}})
    write(folder / "expected.json", expected(t))
    write(folder / STAMP, fingerprints(folder))

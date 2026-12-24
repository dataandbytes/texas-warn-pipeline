"""Checks on the real saved data and the generated Power BI project."""
import json
from pathlib import Path

import openpyxl
import pytest

from texas_warn import cli, model, report, source

ROOT = Path(__file__).parents[1]


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    out = tmp_path_factory.mktemp("build")
    return cli.pipeline(ROOT, out), out


def test_totals_match_a_separate_reading_of_the_workbooks(built):
    """Deliberately shares no code with the pipeline."""
    rows, naive = set(), 0
    for entry in source.load_manifest(ROOT / "data").values():
        sheet = openpyxl.load_workbook(ROOT / "data" / "raw" / entry["file"], data_only=True).worksheets[0]
        for r in list(sheet.values)[1:]:
            if r[0] is not None:
                rows.add(tuple(" ".join(str(v).split()) for v in r[:8]))
                naive += r[4] or 0
    jobs = sum(int(r[4]) for r in rows if r[4] != "None")
    kept, replaced = built[0]["notices"], [e for e in built[0]["excluded"] if e["reason"] == "superseded"]
    assert len(kept) + len(replaced) == len(rows)
    assert sum(n["jobs"] or 0 for n in kept + replaced) == jobs
    assert naive > jobs  # simply stacking the files overstates the total


def test_two_builds_are_identical(built, tmp_path):
    cli.pipeline(ROOT, tmp_path)
    assert cli.outputs(tmp_path) == cli.outputs(built[1])


def test_build_stamp_order_does_not_depend_on_the_system(built):
    names = list(json.loads((built[1] / "powerbi" / report.STAMP).read_text(encoding="utf-8")))
    assert names == sorted(names)


def test_committed_outputs_are_up_to_date(built):
    assert cli.outputs(ROOT) == cli.outputs(built[1])


def test_edits_made_in_desktop_are_not_overwritten(built, tmp_path):
    cli.pipeline(ROOT, tmp_path)
    page = next((tmp_path / "powerbi").rglob("page.json"))
    page.write_text(page.read_text(encoding="utf-8") + " ", encoding="utf-8")
    with pytest.raises(report.EditedError):
        cli.pipeline(ROOT, tmp_path)
    cli.pipeline(ROOT, tmp_path, force=True)


def test_a_file_in_use_leaves_the_old_outputs_whole(built, tmp_path, monkeypatch):
    cli.pipeline(ROOT, tmp_path)
    before, real = cli.outputs(tmp_path), cli.os.rename

    def rename(a, b):
        if Path(a) == tmp_path / "powerbi":
            raise PermissionError("in use")
        real(a, b)
    monkeypatch.setattr(cli.os, "rename", rename)
    with pytest.raises(OSError, match="nothing was changed"):
        cli.pipeline(ROOT, tmp_path)
    assert cli.outputs(tmp_path) == before
    assert not list(tmp_path.glob(".build-*"))


def test_mistakes_give_a_message_not_a_traceback(tmp_path, capsys):
    assert cli.main(["--root", str(tmp_path), "build"]) == 1
    assert "not the project folder" in capsys.readouterr().err


def test_every_field_and_link_in_the_report_exists(built):
    measures = {m[0] for m in model.MEASURES}
    text = {k: v for k, v in model.files(built[0], report.NAME).items() if k.startswith("tables/")}
    pages = report.pages(built[0], "2026-01-01")
    ids = {p.id for p in pages}

    def walk(o):
        if isinstance(o, dict):
            if "Property" in o and "SourceRef" in o.get("Expression", {}) and "Entity" in o["Expression"]["SourceRef"]:
                table, name = o["Expression"]["SourceRef"]["Entity"], o["Property"]
                assert name in measures if table == "_Measures" else f"column '{name}'" in text[f"tables/{table}.tmdl"], (table, name)
            if "navigationSection" in o:
                assert o["navigationSection"]["expr"]["Literal"]["Value"].strip("'") in ids
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    for p in pages:
        assert len({v["name"] for v in p.visuals}) == len(p.visuals)
        for v in p.visuals:
            box = v["position"]
            assert box["x"] >= 0 and box["y"] >= 0 and box["x"] + box["width"] <= report.W and box["y"] + box["height"] <= report.H
            walk(v)


def test_text_is_escaped_for_power_query():
    assert model.m_value('Store "A" #(1)') == '"Store ""A"" #(#)(1)"'


def test_expected_answers_cover_every_year(built):
    names = {e["name"] for e in json.loads((built[1] / "powerbi" / "expected.json").read_text(encoding="utf-8"))}
    assert {f"{r['source_year']} jobs by notice date" for r in built[0]["reconciliation"]} <= names

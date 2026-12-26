"""The Prefect flow gives the same result as the plain commands, and stops where it should."""
import shutil
from pathlib import Path

import pytest
from helpers import row, workbook
from prefect.settings import PREFECT_API_URL, temporary_settings
from prefect.testing.utilities import prefect_test_harness

from texas_warn import cli, flow, source

ROOT = Path(__file__).parents[1]


@pytest.fixture(scope="module", autouse=True)
def prefect():
    with prefect_test_harness(server_startup_timeout=120):
        yield


@pytest.fixture
def project(tmp_path):
    """A copy of the real inputs, with no outputs yet."""
    shutil.copytree(ROOT / "data", tmp_path / "data", ignore=shutil.ignore_patterns("curated"))
    return tmp_path


@pytest.fixture
def website(monkeypatch):
    """Stands in for the state's website, serving the saved workbooks. Tests may replace a file."""
    files = {e["url"]: (ROOT / "data" / "raw" / e["file"]).read_bytes() for e in source.load_manifest(ROOT / "data").values()}
    monkeypatch.setattr(source, "download", files.__getitem__)
    return files


def test_flow_gives_the_committed_outputs(project, website):
    flow.texas_warn(project)
    assert cli.outputs(project) == cli.outputs(ROOT)


def test_flow_can_run_without_the_internet(project, monkeypatch):
    monkeypatch.setattr(source, "download", lambda url: pytest.fail("used the network"))
    flow.texas_warn(project, fetch=False)
    assert cli.outputs(project) == cli.outputs(ROOT)


def test_a_failed_download_is_tried_again(project, website, monkeypatch):
    monkeypatch.setattr(flow, "download", flow.download.with_options(retry_delay_seconds=0))
    calls, first = [], next(iter(website))

    def flaky(url):
        calls.append(url)
        if url == first and calls.count(url) == 1:
            raise OSError("connection reset")
        return website[url]
    monkeypatch.setattr(source, "download", flaky)
    flow.texas_warn(project)
    assert calls.count(first) == 2


def test_a_bad_download_stops_the_flow_and_changes_nothing(project, website):
    before = {p.name: p.read_bytes() for p in (project / "data" / "raw").iterdir()}
    website[max(website)] = b"<html>Not found</html>"
    with pytest.raises(source.SourceError, match="not a readable"):
        flow.texas_warn(project)
    assert {p.name: p.read_bytes() for p in (project / "data" / "raw").iterdir()} == before
    assert not (project / "powerbi").exists()


def test_data_that_fails_validation_is_not_loaded(project, website):
    website[max(website)] = workbook(row(notice="2026-01-05", layoff="2026-03-05", city="Ft. Nowhere"))
    with pytest.raises(Exception, match="looks abbreviated"):
        flow.texas_warn(project, allow_shrink=True)
    assert not (project / "powerbi").exists()


def test_serve_without_a_server_says_what_to_do(capsys):
    with temporary_settings(restore_defaults={PREFECT_API_URL}):
        assert cli.main(["--root", str(ROOT), "serve"]) == 1
    assert "prefect server start" in capsys.readouterr().err

"""The Prefect flow gives the same result as the plain commands, and stops where it should."""
import json
import shutil
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest
from helpers import row, workbook
from prefect.settings import PREFECT_API_URL, temporary_settings
from prefect.testing.utilities import prefect_test_harness

from texas_warn import alerts, cli, flow, source

ROOT = Path(__file__).parents[1]


@pytest.fixture(scope="module", autouse=True)
def prefect():
    with prefect_test_harness(server_startup_timeout=120):
        yield


@pytest.fixture
def inbox(monkeypatch):
    """A real web server on this machine that receives the alerts."""
    got = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            got.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_response(200)
            self.end_headers()

        def log_message(self, *_):
            pass
    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv(alerts.SETTING, f"json://127.0.0.1:{server.server_port}/secret-token")
    yield got
    server.shutdown()
    server.server_close()


@pytest.fixture(autouse=True)
def no_real_alerts(monkeypatch):
    """Never send test failures to the address set on this machine."""
    monkeypatch.delenv(alerts.SETTING, raising=False)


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


def test_a_failed_run_sends_one_alert_with_the_reason(project, website, inbox):
    website[max(website)] = b"<html>Not found</html>"
    with pytest.raises(source.SourceError):
        flow.texas_warn(project)
    assert len(inbox) == 1
    assert "failed" in inbox[0]["title"] and "not a readable Excel workbook" in inbox[0]["message"]


def test_a_good_run_sends_nothing(project, website, inbox):
    flow.texas_warn(project)
    assert inbox == []


def test_a_broken_alert_does_not_hide_the_real_error(project, website, monkeypatch, caplog):
    monkeypatch.setenv(alerts.SETTING, "json://127.0.0.1:1/secret-token")
    website[max(website)] = b"<html>Not found</html>"
    with pytest.raises(source.SourceError, match="not a readable"):
        flow.texas_warn(project)
    assert "No alert was sent" in caplog.text
    assert "secret-token" not in caplog.text


def test_test_alert_command(inbox, capsys, monkeypatch):
    command = ["--root", str(ROOT), "test-alert"]
    assert cli.main(command) == 0 and len(inbox) == 1
    monkeypatch.setenv(alerts.SETTING, "nonsense-secret")
    assert cli.main(command) == 1
    monkeypatch.delenv(alerts.SETTING)
    assert cli.main(command) == 1
    err = capsys.readouterr().err
    assert "Apprise understands" in err and "is not set" in err and "secret" not in err

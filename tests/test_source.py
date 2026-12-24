from datetime import datetime, timezone

import pytest
from helpers import row, workbook

from texas_warn import source

URL = "https://example.test/warn-2023.xlsx"
DAY1, DAY2 = datetime(2026, 1, 1, tzinfo=timezone.utc), datetime(2026, 2, 1, tzinfo=timezone.utc)


@pytest.fixture
def data(tmp_path):
    (tmp_path / "sources.toml").write_text(f'page = "https://example.test"\n[files]\n2023 = "{URL}"\n', encoding="utf-8")
    return tmp_path


def test_fetch_records_what_it_saved_and_reads_it_back(data):
    source.fetch(data, lambda u: workbook(row()), DAY1)
    assert source.load_manifest(data)["2023"]["retrieved_at"] == "2026-01-01T00:00:00Z"
    assert source.read_raw(data)[2023][0]["JOB_SITE_NAME"] == "Acme"


def test_unchanged_file_keeps_its_original_date(data):
    content = workbook(row())
    source.fetch(data, lambda u: content, DAY1)
    before = (data / "raw" / "manifest.json").read_bytes()
    assert "unchanged" in source.fetch(data, lambda u: content, DAY2)[0]
    assert (data / "raw" / "manifest.json").read_bytes() == before


def test_altered_file_is_rejected(data):
    source.fetch(data, lambda u: workbook(row()), DAY1)
    (data / "raw" / "warn-2023.xlsx").write_bytes(workbook(row(jobs=999)))
    with pytest.raises(source.SourceError, match="SHA-256"):
        source.read_raw(data)


@pytest.mark.parametrize("content, message", [
    (b"<html>Not found</html>", "not a readable"),
    (workbook(row(), header=("NOTICE_DATE", "NEW_COLUMN")), "expected columns"),
    (workbook(), "no data rows"),
])
def test_bad_download_saves_nothing(data, content, message):
    with pytest.raises(source.SourceError, match=message):
        source.fetch(data, lambda u: content, DAY1)
    assert not (data / "raw").exists()


def test_a_file_that_lost_rows_needs_confirmation(data):
    source.fetch(data, lambda u: workbook(row(), row(site="Beta")), DAY1)
    with pytest.raises(source.SourceError, match="fewer|rows last time"):
        source.fetch(data, lambda u: workbook(row()), DAY2)
    source.fetch(data, lambda u: workbook(row()), DAY2, allow_shrink=True)
    assert source.load_manifest(data)["2023"]["rows"] == 1

import pytest
from helpers import raw, row

from texas_warn.clean import DataError, clean
from texas_warn.validate import problems

ALIASES = {("city", "Ft. Worth"): "Fort Worth"}


def run(files):
    out = clean(files, ALIASES)
    assert problems(out) == []
    return out


def jobs(t):
    return sum(n["jobs"] or 0 for n in t["notices"])


def flags(t):
    return [n["flags"] for n in t["notices"]]


def test_prior_year_rows_in_a_later_file_are_counted_once():
    a, b = row(), row(notice="2024-02-01", layoff="2024-04-01", jobs=50)
    t = run({2023: raw(a), 2024: raw(b, a)})
    assert jobs(t) == 150
    assert [(e["source_year"], e["reason"]) for e in t["excluded"]] == [(2024, "carried_over")]


def test_prior_year_row_missing_from_its_own_file_stops_the_build():
    with pytest.raises(DataError, match="not in the 2023 file"):
        clean({2023: raw(row()), 2024: raw(row(site="Only in the later file"))}, ALIASES)


def test_exact_duplicates_are_removed_but_similar_rows_are_kept():
    t = run({2023: raw(row(), row(), row(jobs=99), row(city="Dallas"))})
    assert len(t["notices"]) == 3
    assert t["excluded"][0]["reason"] == "duplicate"


def test_blank_job_count_stays_blank_rather_than_zero():
    t = run({2023: raw(row(jobs=None))})
    assert t["notices"][0]["jobs"] is None
    assert flags(t) == ["jobs_missing"]


@pytest.mark.parametrize("layoff, kept, flag", [
    ("1930-05-01", False, "layoff_date_implausible"),
    (None, False, "layoff_date_missing"),
    ("2022-05-01", True, "late_notice"),
    ("2023-12-21", True, ""),
])
def test_layoff_dates(layoff, kept, flag):
    t = run({2023: raw(row(layoff=layoff))})
    assert (t["notices"][0]["layoff_date"] is not None) == kept
    assert flags(t) == [flag]
    assert jobs(t) == 100


def test_city_spellings_are_merged_and_stray_line_breaks_removed():
    t = run({2023: raw(row(city="Ft. Worth", site="AHS Sherman Medical\nCenter"), row(city="Fort Worth"))})
    assert {n["city"] for n in t["notices"]} == {"Fort Worth"}
    assert "AHS Sherman Medical Center" in {n["job_site"] for n in t["notices"]}


def test_an_update_with_the_same_job_count_replaces_the_original():
    first = row(site="Acme, Inc. (Plant B", jobs=500)
    update = row(site="Acme, Inc (Plant B) Updated", jobs=500, notice="2023-08-01", layoff="2023-10-01")
    t = run({2023: raw(first, update)})
    assert jobs(t) == 500
    assert t["notices"][0]["layoff_date"].isoformat() == "2023-10-01"
    assert t["excluded"][0]["reason"] == "superseded"


def test_an_update_with_another_job_count_never_removes_the_original():
    t = run({2023: raw(row(site="Zeta", jobs=4072), row(site="Zeta (Updated June 2023)", jobs=33, notice="2023-06-01"))})
    assert jobs(t) == 4105
    assert flags(t) == ["", "update_unmatched"]


def test_same_site_and_jobs_without_an_update_marker_are_both_kept():
    assert jobs(run({2023: raw(row(), row(notice="2023-08-01"))})) == 200


def test_an_unknown_city_abbreviation_is_reported():
    t = clean({2023: raw(row(city="Ft. Stockton"))}, ALIASES)
    assert any("abbreviated" in p for p in problems(t))


@pytest.mark.parametrize("bad", ["12", 1.5, -3])
def test_unexpected_job_values_stop_the_build(bad):
    with pytest.raises(DataError, match="whole number"):
        clean({2023: raw(row(jobs=bad))}, ALIASES)


def test_ids_do_not_depend_on_row_order():
    a, b = row(), row(site="Beta")
    first, second = run({2023: raw(a, b)}), run({2023: raw(b, a)})
    assert [n["notice_id"] for n in first["notices"]] == [n["notice_id"] for n in second["notices"]]

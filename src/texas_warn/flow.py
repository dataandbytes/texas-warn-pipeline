"""The same pipeline as `texas-warn fetch` then `build`, run as a Prefect flow.

Prefect adds retries, a schedule, logs and a run history. The rules stay in the other modules, so
the flow and the plain commands cannot give different answers.
"""
from pathlib import Path

from prefect import flow, get_run_logger, task
from prefect.artifacts import create_table_artifact
from prefect.cache_policies import NO_CACHE
from prefect.schedules import Cron
from prefect.settings import PREFECT_API_URL
from prefect.task_runners import ThreadPoolTaskRunner

# Absolute imports: `serve` loads this file by its path, where relative imports do not work.
from texas_warn import alerts, clean, cli, source


# Only the network is worth retrying. Every other step gives the same answer each time.
@task(name="extract: download", task_run_name="extract: download {year}", retries=3, retry_delay_seconds=[5, 30, 120],
      cache_policy=NO_CACHE)
def download(year: int, url: str) -> bytes:
    return source.download(url)


@task(name="extract: save raw files", cache_policy=NO_CACHE)
def save_raw(data: Path, contents: dict[str, bytes], allow_shrink: bool) -> None:
    """Check every download first, then save all of them or none."""
    for line in source.fetch(data, get=contents.__getitem__, allow_shrink=allow_shrink):
        get_run_logger().info(line)


@task(name="extract: read raw files", cache_policy=NO_CACHE)
def read_raw(data: Path) -> dict[int, list[dict]]:
    return source.read_raw(data)


@task(name="transform: clean", cache_policy=NO_CACHE)
def transform(data: Path, raw: dict[int, list[dict]]) -> dict[str, list[dict]]:
    return clean.clean(raw, cli.aliases(data))


@task(name="transform: validate", cache_policy=NO_CACHE)
def validate(tables: dict[str, list[dict]]) -> dict[str, list[dict]]:
    return cli.validated(tables)


@task(name="load: CSVs and Power BI project", cache_policy=NO_CACHE)
def load(tables: dict[str, list[dict]], root: Path, force: bool) -> None:
    cli.load(tables, root, root, force)


@task(name="verify: compare with a fresh rebuild", cache_policy=NO_CACHE)
def verify(root: Path) -> None:
    diff = cli.check(root)
    if diff:
        raise clean.DataError("outputs differ from a fresh rebuild:\n  " + "\n  ".join(diff[:20]))


@task(name="publish: run summary", cache_policy=NO_CACHE)
def publish(tables: dict[str, list[dict]]) -> None:
    """Show the reconciliation and the quality rules on the run's Artifacts tab."""
    create_table_artifact(key="reconciliation", table=tables["reconciliation"], description="Every row and job in the state's files: kept, or left out and why")
    create_table_artifact(key="data-quality", table=tables["quality"], description="Rows and jobs touched by each cleaning rule")
    get_run_logger().info(cli.summary(tables))


# Three downloads at a time, to be polite to the state's website.
@flow(name="texas-warn", task_runner=ThreadPoolTaskRunner(max_workers=3),
      on_failure=[alerts.run_failed], on_crashed=[alerts.run_failed])
def texas_warn(root: Path, fetch: bool = True, allow_shrink: bool = False, force: bool = False) -> None:
    """Extract, transform, load, verify. With fetch=False it starts from the saved workbooks."""
    data = root / "data"
    if fetch:
        _, urls = source.load_sources(data)
        files = download.map(list(urls), list(urls.values())).result()
        save_raw(data, dict(zip(urls.values(), files)), allow_shrink)
    tables = validate(transform(data, read_raw(data)))
    load(tables, root, force)
    verify(root)
    publish(tables)


def serve(root: Path, cron: str) -> None:
    """Stay running and start the flow on a schedule. Needs a Prefect server."""
    if not PREFECT_API_URL.value():  # Prefect would only warn, then wait for ever without running anything
        raise ValueError("no Prefect server. Run `prefect server start` in another window, set PREFECT_API_URL "
                         "to the address it prints, then try again")
    if alerts.channel() is None:
        print(f"Warning: {alerts.SETTING} is not set, so nobody will be told if a run fails")
    texas_warn.serve(name="scheduled", schedule=Cron(cron, timezone="America/Chicago"), parameters={"root": str(root)},
                     limit=1)  # two runs at once would write to the same files

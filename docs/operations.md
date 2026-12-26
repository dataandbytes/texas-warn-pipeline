# Operations runbook

## After a scheduled run

1. Open <http://127.0.0.1:4200> and check that the run is **Completed**.
2. Open its **Artifacts**. In `reconciliation`, the latest year should have at least as many rows as last time.
3. Run `git status`. No changes means the state published nothing new.
4. If files changed, review them, run `uv run pytest`, and commit `data` and `powerbi` together.
5. If the figures changed, run `scripts/verify.ps1` on a PC with Power BI Desktop.

## When a run fails

The failed task names the stage, and its log gives the reason. If the download, save, read, clean, validate or load stage fails, the last good CSVs and report stay in place.

| Message | Meaning | What to do |
|---|---|---|
| A network error, after the retries | The website is down or a link has moved | Try again later. If a link moved, correct it in `data/sources.toml` |
| `not a readable Excel workbook` or `expected columns` | The state changed the file | Open the file from the website. Update `source.py` if the change is permanent |
| `rows last time` | The file has fewer rows than before | Find out what was removed. If it is correct, run with `--allow-shrink` |
| `does not match its recorded SHA-256` | A saved workbook was altered | Restore it with Git |
| `is not a date` or `is not a whole number of jobs` | A value the rules do not cover | Decide how to treat it, then add a rule and a test |
| `looks abbreviated` or `same city spelled` | A new spelling of a city | Add it to `data/reference/aliases.csv` |
| `a file is in use` | The report is open | Close Power BI Desktop, then run again |
| The report was edited since the last build | Someone changed it in Desktop | Keep the changes elsewhere, or run with `--force` to replace them |
| `outputs differ from a fresh rebuild` | The files changed during the run | Check that nothing else is writing to the folder, then run again |
| `no Prefect server` | `serve` has no server to use | Start one and set `PREFECT_API_URL` |

Use `uv run texas-warn run --no-fetch` to try again from the saved files, without downloading.

## Alerts

Set `TEXAS_WARN_ALERT_URL` before starting `serve`. Restart `serve` after changing it. The [Apprise wiki](https://github.com/caronc/apprise/wiki) lists the address format for each service, and several addresses can be separated by spaces. Run `uv run texas-warn test-alert` after every change.

An alert is sent when a run fails or crashes, after any download retries. If the alert itself cannot be sent, the run's log says `No alert was sent`. Nothing is sent if the PC is off or `serve` has stopped, because no run starts.

## Go back to the last committed version

This discards every uncommitted change in both folders, so look at `git status` first.

```powershell
git restore data powerbi
```

## Add a new year

1. Each January, copy the new file's link from the [state's page](https://www.twc.texas.gov/data-reports/warn-notice) into `data/sources.toml`.
2. Run `uv run texas-warn run`.
3. Follow the steps under "After a scheduled run".

## Settings

| Setting | Where | Default |
|---|---|---|
| Source files | `data/sources.toml` | One link per year |
| Schedule | `serve --cron` | `0 7 * * 1`, Texas time |
| Prefect server | `PREFECT_API_URL` | None. `run` starts a temporary server; `serve` needs a real one |
| Alert address | `TEXAS_WARN_ALERT_URL` | None, so no alerts |
| Download retries | `flow.py` | 3, after 5, 30 and 120 seconds |
| Downloads at once | `flow.py` | 3 |

If uv reports `invalid peer certificate`, your network may use its own certificate. Set `UV_NATIVE_TLS=1` to use the ones Windows trusts.

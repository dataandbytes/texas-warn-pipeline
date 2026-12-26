# Texas WARN pipeline

[![check](https://github.com/dataandbytes/texas-warn-pipeline/actions/workflows/check.yml/badge.svg?branch=main)](https://github.com/dataandbytes/texas-warn-pipeline/actions/workflows/check.yml) [![MIT licence](https://img.shields.io/badge/licence-MIT-blue.svg)](LICENSE) ![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg) ![Orchestrated with Prefect 3](https://img.shields.io/badge/orchestrated%20with-Prefect%203-blue.svg)

An orchestrated data pipeline that turns the state of Texas's public layoff notices into a tested Power BI report. It extracts the state's spreadsheets, cleans and validates them, loads CSVs and a Power BI project, and proves that the result can be rebuilt byte for byte.

**Watch the five-minute walkthrough:** I Added Up 7 Excel Files. The Total Was Wrong by 26,153

[![Watch the video on YouTube](docs/images/video.jpg)](https://youtu.be/u7H-2oBBVxM)

![Overview page](docs/images/overview.png)

**Contents:** [The problem](#the-problem) · [Architecture](#architecture) · [Quick start](#quick-start) · [Commands](#commands) · [Orchestration](#orchestration) · [Controls](#controls) · [Testing](#testing) · [Project layout](#project-layout) · [Limits](#limits)

## The problem

Texas employers must tell the state before a large layoff. The Texas Workforce Commission publishes those notices as one Excel file per year. Adding the files together looks simple and gives the wrong answer:

- **The 2024 file repeats every 2023 notice.** Stacking the files counts 24,009 jobs twice.
- **Five rows are exact duplicates**, worth another 274 jobs.
- **Some notices are filed again as "Updated".** Tyson Foods' 1,761 Amarillo jobs appear in both 2025 and 2026.
- **Some layoff dates are impossible** (1930, 2010, 2012) and some are blank.
- **Cities have several spellings.** "Ft. Worth" and "Fort Worth" become two bars on a chart.

The pipeline handles each of these with a named rule. Every row it leaves out is listed with the reason in [excluded.csv](data/curated/excluded.csv), and the report shows the full reconciliation.

![Data and method page](docs/images/data-method.png)

## Architecture

```mermaid
flowchart LR
    S[State website] --> A
    subgraph Extract
        A[Download<br/>one task per year, retried] --> B[Save raw files<br/>all or none] --> C[Read raw files<br/>check SHA-256]
    end
    subgraph Transform
        D[Clean] --> E[Validate]
    end
    subgraph Load
        F[CSVs and<br/>Power BI project]
    end
    C --> D
    E --> F --> G[Verify<br/>against a fresh rebuild] --> H[Publish<br/>run summary]
```

| Layer | Where | What it holds |
|---|---|---|
| Raw | [data/raw](data/raw) | The state's workbooks, unchanged, with a manifest of source, time, size, row count and SHA-256 |
| Reference | [data/reference](data/reference) | Standard spellings of cities and workforce areas |
| Curated | [data/curated](data/curated) | Notices, excluded rows, reconciliation and data quality results |
| Report | [powerbi](powerbi) | The Power BI project, as text that can be reviewed |

**Built with:** Python, openpyxl, Prefect 3, Power BI (PBIP), uv, pytest and GitHub Actions.

Only the download step uses the internet. Everything after it is worked out from the saved files, with no clock, no randomness and pinned versions, so the same files always produce the same bytes.

## Quick start

You need [uv](https://docs.astral.sh/uv/) and Git. uv installs Python and the pinned packages.

```powershell
git clone https://github.com/dataandbytes/texas-warn-pipeline.git
cd texas-warn-pipeline
uv run texas-warn run
```

To see the report, open `powerbi/TexasWARN.pbip` in Power BI Desktop and select **Refresh** the first time. The data is inside the project, so there are no file paths to fix.

## Commands

| Command | What it does |
|---|---|
| `uv run texas-warn run` | Runs the whole pipeline once as a Prefect flow. Add `--no-fetch` to stay offline |
| `uv run texas-warn serve` | Runs that flow on a schedule |
| `uv run texas-warn test-alert` | Sends a test message to the address that failed runs are reported to |
| `uv run texas-warn fetch` | Downloads the latest state files. Follow it with `build` |
| `uv run texas-warn build` | Rebuilds the CSVs and the report from the saved files |
| `uv run texas-warn check` | Proves the committed outputs match a fresh rebuild |
| `uv run pytest` | Runs the tests |

Every command returns exit code 0 on success and a non-zero code on failure. Close the report in Power BI Desktop before building. If you edited it there, the build stops rather than overwrite your work.

`fetch`, `build` and `check` do not need Prefect. The flow calls the same functions, so both routes give the same files.

## Orchestration

[Prefect](https://www.prefect.io/) runs the pipeline as one flow, defined in [flow.py](src/texas_warn/flow.py). It adds a schedule, retries, logs and a run history. Each run also publishes its reconciliation and data quality tables on the **Artifacts** tab.

Start a server and leave it open:

```powershell
uv run prefect server start
```

Then, in a second window, start the schedule:

```powershell
$env:PREFECT_API_URL = "http://127.0.0.1:4200/api"
uv run texas-warn serve
```

The flow then runs every Monday at 07:00 Texas time, one run at a time. Use `--cron` for another schedule. Runs, logs and artifacts are at <http://127.0.0.1:4200>.

### Failure alerts

If a run fails or crashes, the pipeline sends a message with the reason and a link to the logs. It can go to email, Slack, Teams, Discord and [many others](https://github.com/caronc/apprise/wiki). Set the address in the window that runs `serve`, before you start it, and test it:

```powershell
$env:TEXAS_WARN_ALERT_URL = "<your address>"
uv run texas-warn test-alert
```

The address usually contains a password or token, so do not commit it. Without an address, `serve` warns you when it starts.

The [operations runbook](docs/operations.md) covers failures, recovery and adding a new year.

## Controls

| Risk | Control |
|---|---|
| The website is briefly unavailable | Each download is tried up to four times |
| The state changes a file's layout | Column names are checked, and nothing is saved unless every file passes |
| Notices disappear from a file | A file with fewer rows than last time is refused until a person accepts it |
| A saved file is altered | Its SHA-256 is checked on every read |
| Rows or jobs go missing in cleaning | Every file must equal kept plus excluded, for both rows and jobs |
| A value the rules do not cover | The run stops and names the row or value |
| A build fails halfway | The old outputs are put back |
| A run fails and nobody notices | An alert goes out with the reason and a link to the logs |
| Someone edited the report by hand | The build stops rather than overwrite it |
| Results differ between machines | Versions are locked, and GitHub rebuilds everything on Windows and Linux |

The pipeline reads public files and needs no passwords or keys. The only secret is the alert address, which is read from the environment and never logged.

## Testing

1. **Rules:** each cleaning rule has its own test on small invented files.
2. **Real data:** a separate reading of the workbooks, sharing no code with the pipeline, must reach the same totals.
3. **Repeatability:** two builds must be identical to each other and to the committed files.
4. **Orchestration:** the Prefect flow must produce the committed files too, retry a failed download, and load nothing when a check fails. A failed run must send an alert.
5. **Power BI:** `scripts/verify.ps1` opens the report, refreshes it, and compares its figures with answers worked out in Python. It needs Windows and Power BI Desktop, so it runs on a PC and not on GitHub. Run `scripts/setup-tools.ps1` once first.

The first four run on GitHub for every pull request and every push to `main`.

## Project layout

```text
src/texas_warn/
  source.py      extract: download, fingerprint and read the workbooks
  clean.py       transform: the cleaning rules
  validate.py    checks that must pass before anything is loaded
  model.py       load: the Power BI data model
  report.py      load: the Power BI pages
  flow.py        the Prefect flow
  alerts.py      messages about failed runs
  cli.py         the commands
data/            raw, reference and curated data
powerbi/         the generated Power BI project
tests/           the tests
docs/            data dictionary, design decisions and runbook
scripts/         Power BI checks for Windows
```

## Limits

**The data.** These are announced layoffs. Employers can cancel or change them, and the state files do not say which did. The WARN Act mainly covers employers with 100 or more workers, so smaller layoffs are missing. Seven more notices are marked as updated but match no original with the same job count. They stay in, because the source does not say whether they replace or add to the original.

**The deployment.** The setup above runs on one machine. Before a team relies on it, it needs:

- a Prefect server that is always on, with sign-in and a backed-up database, or Prefect Cloud
- a check that runs are happening at all, because a PC that is switched off cannot send an alert
- a step that commits or publishes new outputs, because the flow only updates local files
- a scheduled refresh in the Power BI service, if the report is shared there

## Documentation

[Data dictionary](docs/data-dictionary.md) · [Design decisions](docs/decisions.md) · [Operations runbook](docs/operations.md)

## Where it came from

This rebuilds my 2024 project, [PowerBiProjects](https://github.com/dataandbytes/PowerBiProjects). Its two pages gave different totals for 2023. The gap, 973 jobs, equals the notices filed in 2022 for layoffs in 2023.

Source: [Texas Workforce Commission WARN notices](https://www.twc.texas.gov/data-reports/warn-notice).

## Licence

The code is under the [MIT licence](LICENSE). It does not cover the state's workbooks in `data/raw`, which come from the Texas Workforce Commission, or the base theme file, which comes from Microsoft Power BI Desktop.

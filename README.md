# Texas WARN pipeline

[![check](https://github.com/dataandbytes/texas-warn-pipeline/actions/workflows/check.yml/badge.svg?branch=main)](https://github.com/dataandbytes/texas-warn-pipeline/actions/workflows/check.yml) [![MIT licence](https://img.shields.io/badge/licence-MIT-blue.svg)](LICENSE)

Texas employers must tell the state before a large layoff. This project takes those public notices from the state's spreadsheets to a tested Power BI report, and gives the same result every time it runs.

**Watch the five-minute walkthrough:** I Added Up 7 Excel Files. The Total Was Wrong by 26,153

[![Watch the video on YouTube](docs/images/video.jpg)](https://youtu.be/u7H-2oBBVxM)

![Overview page](docs/images/overview.png)

## Why it needs a pipeline

The Texas Workforce Commission publishes one Excel file per year. Adding them together looks simple and gives the wrong answer:

- **The 2024 file repeats every 2023 notice.** Stacking the files counts 24,009 jobs twice.
- **Five rows are exact duplicates**, worth another 274 jobs.
- **Some notices are filed again as "Updated".** Tyson Foods' 1,761 Amarillo jobs appear in both 2025 and 2026.
- **Some layoff dates are impossible** (1930, 2010, 2012) and some are blank.
- **Cities have several spellings.** "Ft. Worth" and "Fort Worth" become two bars on a chart.

The pipeline handles each of these with a named rule. Every row it leaves out is listed with the reason in [excluded.csv](data/curated/excluded.csv), and the report shows the full reconciliation.

![Data and method page](docs/images/data-method.png)

## How it works

```mermaid
flowchart LR
    A[State website] -->|fetch| B[Saved Excel files<br/>+ SHA-256 manifest]
    B -->|clean| C[Tidy tables]
    C -->|validate| D[CSV files]
    C -->|validate| E[Power BI project]
    C --> F[Expected answers]
    E --> G{verify}
    F --> G
```

Only `fetch` uses the internet. Everything after it is worked out from the saved files, with no clock, no randomness and pinned versions, so the same files always produce the same bytes. The tests and the GitHub workflow rebuild everything and fail if a single file differs.

## Open the report

You need Power BI Desktop. Open `powerbi/TexasWARN.pbip` and select **Refresh** the first time. The data is inside the project, so there are no file paths to fix.

## Run the pipeline

You need [uv](https://docs.astral.sh/uv/).

| Command | What it does |
|---|---|
| `uv run texas-warn build` | Rebuilds the CSVs and the report from the saved files |
| `uv run texas-warn check` | Proves the committed outputs match a fresh rebuild |
| `uv run pytest` | Runs the tests |
| `uv run texas-warn fetch` | Downloads the latest state files. Follow it with `build` |

Close the report in Power BI Desktop before building. If you edited it there, `build` stops rather than overwrite your work.

## How it is tested

1. **Rules:** each cleaning rule has its own test on small invented files.
2. **Real data:** a separate reading of the workbooks, sharing no code with the pipeline, must reach the same totals.
3. **Repeatability:** two builds must be identical to each other and to the committed files.
4. **Power BI:** `scripts/verify.ps1` opens the report, refreshes it, and compares its figures with answers worked out in Python. It needs Windows and Power BI Desktop, so it runs on a PC and not on GitHub. Run `scripts/setup-tools.ps1` once first.

## Reading the numbers

These are announced layoffs. Employers can cancel or change them, and the state files do not say which did. The WARN Act mainly covers employers with 100 or more workers, so smaller layoffs are missing. Seven more notices are marked as updated but match no original with the same job count. They stay in, because the source does not say whether they replace or add to the original.

More detail: [data dictionary](docs/data-dictionary.md) · [design decisions](docs/decisions.md)

## Where it came from

This rebuilds my 2024 project, [PowerBiProjects](https://github.com/dataandbytes/PowerBiProjects). Its two pages gave different totals for 2023. The gap, 973 jobs, equals the notices filed in 2022 for layoffs in 2023.

Source: [Texas Workforce Commission WARN notices](https://www.twc.texas.gov/data-reports/warn-notice).

## Licence

The code is under the [MIT licence](LICENSE). It does not cover the state's workbooks in `data/raw`, which come from the Texas Workforce Commission, or the base theme file, which comes from Microsoft Power BI Desktop.

# Data dictionary

All files are in `data/curated` and are rebuilt by `texas-warn build`. Do not edit them by hand.

## notices.csv: one row per notice kept

| Column | Meaning |
|---|---|
| `notice_id` | Fingerprint of the notice's content. It stays the same if rows move within a file |
| `notice_date` | Date on the employer's notice |
| `layoff_date` | Planned layoff date. Blank if missing or impossible in the source |
| `received_date` | Date the state's workforce team received the notice |
| `job_site` | Employer or site name as filed, with extra spaces and line breaks removed |
| `city`, `county` | Location of the job site. City spellings are standardised |
| `workforce_area` | Texas workforce development area. "Not stated" if the source says "None" |
| `jobs` | Jobs affected. Blank means the source gave no number, not zero |
| `flags` | Rules that touched this row, separated by `;`. The rules are listed in `quality.csv` |
| `source_year`, `source_row` | File and Excel row the notice came from |

## Other files

| File | Contents |
|---|---|
| `excluded.csv` | Every row left out, with its source row and the reason |
| `reconciliation.csv` | For each state file: rows and jobs read, removed and kept |
| `quality.csv` | Each rule, what it does, and how many rows and jobs it touched |

## Inputs

| File | Contents |
|---|---|
| `data/sources.toml` | Address of each year's workbook |
| `data/raw/manifest.json` | For each saved workbook: address, download time, size, row count and SHA-256 |
| `data/reference/aliases.csv` | Spellings to standardise. Edit this by hand |

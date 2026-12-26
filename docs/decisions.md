# Design decisions

**Save the state's files in the repository.** The state replaces its files in place, so a download today may differ from one next month. Saving them, with a fingerprint for each, is what makes the report repeatable. They total about 270 KB.

**Use each year's own file.** A notice dated 2023 is taken from the 2023 file only. The build stops if a later file holds an earlier notice that is missing from its own year, because dropping it would lose data.

**Remove only exact duplicates.** Rows must match in all eight columns. Similar rows may be separate notices for the same site, so they stay.

**Replace an original only when its update clearly repeats it.** Some notices are filed again with "Updated" in the name. If the site, city and job count all match, the original is excluded and the update kept, because it has the current layoff date. The jobs then count in the year of the update. Otherwise nothing is removed and the update is flagged. One site filed 4,072 jobs and then an update for 33, so replacing on the name alone would erase thousands of real layoffs.

**Blank impossible dates, but keep the notice.** A layoff date more than 730 days from its notice is treated as a typing error. The notice still counts by notice date.

**Flag late notices, but do not change them.** Twenty-five notices are dated more than 180 days after the layoff. Many are late COVID filings. Others may have the wrong year, but the source cannot confirm it.

**Count by notice date unless told otherwise.** Every notice has one, so nothing goes missing. The Trends page can switch to layoff date.

**Compare part years fairly.** The latest year is compared with the same days of the year before.

**Generate the report from code.** The report is text, so changes can be reviewed like any other code. The data is embedded one row per line, which avoids broken file paths and keeps differences readable. This suits a few thousand rows; a much larger source should be read from a database.

**Keep the tools small.** One Python library reads Excel. Containers and a cloud database would add upkeep without improving a source this size.

**Orchestrate with Prefect, but do not depend on it.** The state updates its files in place, so someone has to look for changes. A Prefect flow does that on a schedule, retries failed downloads and keeps a history of runs. Its tasks only call the functions that `fetch`, `build` and `check` use, so both routes give the same bytes, and a test proves it. Only downloads are retried, because every other step gives the same answer each time. Prefect is an optional extra, so the plain commands work without it.

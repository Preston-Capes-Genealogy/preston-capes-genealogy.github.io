# Preston Capes Genealogy website

The site and combined family tree built from Phil Harris's research on the people of Preston Capes, Northamptonshire. Phil's original Word files live in the separate [Surnames](https://github.com/Preston-Capes-Genealogy/Surnames) repository and are never edited.

## How it fits together

1. `family-tree/export.py` reads the Word files, links people into families, applies `family-tree/corrections.csv`, and writes `family-tree/output/`: the GEDCOM 7 file, `people.json` (used by the website) and `review.csv` (doubtful points worth checking). It needs a Mac, because it uses `textutil`, and the Surnames repository cloned beside this one.
2. `build_site.py` turns `people.json` into the website in `_site/`. It runs anywhere with Python 3 and stops if any internal link is broken. The Village history page combines charts and records from `stats.py` with stories from `explore.py`, which also builds the Research guide. If a correction changes a record holder, the build prints `CHECK THE RECORDS PAGE`, and the wording there needs updating.

```bash
python3 family-tree/export.py
python3 build_site.py
python3 -m http.server 8000 --directory _site
```

## Correcting the tree

Add a row to `family-tree/corrections.csv`, then run both scripts. Never edit the files in `output/`, because they are overwritten. Each person's reference is at the foot of their page. References starting with X are people Phil mentions who have no entry of their own.

| action | id | other | value | meaning |
|---|---|---|---|---|
| `set` | person | `given`, `surname`, `dates` or `sex` | new value | Change a detail. Write dates as Phil does, for example `1704-1765`. |
| `same` | person to keep | X person to remove | | These two are one person. |
| `parents` | child | `father+mother` | | Replace the child's parents. One parent alone is allowed. |
| `no-parents` | child | | | Remove a wrong parent link. |
| `married` | person | spouse | | Add a couple. |

Use the `reason` column to say why, and where the evidence is.

## Links to the original records

Each person's page links to the page of their entry in `assets/ABC-PDFs/`. The page numbers are in `family-tree/output/pdf-pages.json`. The PDFs are made from the Word files in the Surnames repository, so they match the family tree. If a Word file changes, open it in Word, save it as a PDF in that folder, then run `export.py`, `python3 family-tree/pdf_pages.py` and `build_site.py`. `pdf_pages.py` needs `pdftotext` (`brew install poppler`). Word fills in the “Last update” line with today's date when it opens a file, so set it to the right date before saving the PDF. Before December 2026 the site had later PDFs, made in 2014 and 2015, which did not match the tree. They are in the Git history at commit `1f72904`.

## Placing a house on the map

Add a row to `map-data/places.csv` with the house name and village exactly as they appear on the site, and either a British National Grid easting and northing (six figures each) or a latitude and longitude. Give the source and its link. Then run `python3 build_site.py`. The base map in `map-data/basemap.json` is from OpenStreetMap contributors, under the [Open Database Licence](https://www.openstreetmap.org/copyright).

Short notes about a house from other websites are in `map-data/notes.csv`, each with its source.

## Churchyard plots

`graves.py` reads plot numbers from Phil’s memorial notes and builds the Churchyard page. The plan is redrawn from David Wilkinson’s plan on the Preston Capes village website, using the plot positions in `map-data/churchyard.csv`. Permission to use it was requested in December 2026. To take the plan down, set `SHOW_PLAN = False` in `graves.py`, delete `map-data/churchyard.csv`, and rebuild. The list of plots stays, with a link to the village website’s plan.

## Publishing

`.github/workflows/pages.yml` builds and publishes the site when `master` is pushed. Before the first push, set the repository's Settings > Pages > Source to "GitHub Actions"; the old branch-based setting cannot build this site.

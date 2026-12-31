# ris-bridge

[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

`ris-bridge` prepares bibliographic exports from **PubMed, Scopus, SciELO, and LILACS** for screening in **[ASReview](https://asreview.nl/)**, generates **PRISMA 2020** deduplication counts, and converts ASReview's exported decisions back into native **[Zotero](https://www.zotero.org/)** tags.

Works on **Windows, Linux, and macOS** with a simple desktop window (`ris-bridge gui`) or from the command line.

---

## How the workflow fits together

```text
1. Export from databases
   PubMed (.txt / .nbib / PMID list) + Scopus / SciELO / LILACS (.ris)
        │
        ▼
2. Clean & deduplicate (ris-bridge: Tab 1)
   ├──▶ asreview_ready.ris          (import into ASReview)
   ├──▶ asreview_ready_prisma.md    (PRISMA 2020 counts per database)
   └──▶ asreview_ready_audit.csv    (log of every removed duplicate)
        │
        ▼
3. Screen in ASReview & export .ris
        │
        ▼
4. Convert back for Zotero (ris-bridge: Tab 2)
   └──▶ zotero_ready.ris            (decisions become Zotero Tags, not Notes)
```

---

## Quick Start (Desktop Window — No Coding Required)

### 1. Install Python (one-time setup)
- Download and install **Python 3.10 or newer** from [python.org](https://www.python.org/downloads/).
- **Windows users:** check the box **"Add Python to PATH"** on the first screen of the installer.
- **Debian/Ubuntu Linux users:** make sure Tk is installed: `sudo apt install python3-tk`.

### 2. Install `ris-bridge`
Open your terminal (or **PowerShell** on Windows) and run:

```bash
pip install git+https://github.com/guircayres/ris-bridge.git
```

### 3. Open the application
In the same terminal, run:

```bash
ris-bridge gui
```

### 4. Using the window

**Tab 1 — Databases to ASReview**
1. Click **Add files...** and select the files you exported from PubMed (`.txt`, `.nbib`, or a PMID list), Scopus (`.ris`), SciELO (`.ris`), and LILACS (`.ris`).
2. Keep **PRISMA 2020 report (.md)** and **Duplicate audit (.csv)** checked.
3. Click **Prepare for ASReview**.
4. When it finishes, click **Open output folder** and upload `asreview_ready.ris` into **ASReview LAB**.

**Tab 2 — ASReview to Zotero**
1. After screening in ASReview, export your project as `.ris`.
2. In Tab 2, click **Browse...** next to *ASReview RIS* and select that exported file.
3. *(Optional)* Check **Export only Relevant records** if you only want included papers for full-text review.
4. Click **Convert for Zotero**, then import the generated `_zotero.ris` file into Zotero (**File → Import**). Your papers will appear with tags like `ASReview:Relevant` and `ASReview:Irrelevant`, while any notes you wrote during screening stay intact.

---

## What it fixes automatically

- **PubMed formats:** reads native PubMed/MEDLINE `.txt`/`.nbib` files (`PMID- ...`) and plain PMID lists (fetching metadata from NCBI E-utilities) without manual conversion.
- **Character encoding:** reads `UTF-8`, `UTF-8-SIG`, `UTF-16`, `CP1252`, and `ISO-8859-1`, and repairs common UTF-8 mojibake (such as `Ã§Ã£o` from LILACS exports).
- **Field differences:** moves abstracts from `N2` to `AB`, merges multilingual `AB` blocks (English/Portuguese/Spanish in SciELO and LILACS), extracts DOIs from `UR`/`AID`/`LID`, reads Scopus PMIDs from `C2`, and standardizes years and languages.
- **Transparent deduplication:** matches by exact DOI, then exact PMID, then normalized title + year, keeping the record with the most complete metadata (abstract, DOI, year, authors) and logging every removal in a CSV audit file.

---

## Command-Line Usage (Optional)

For automated workflows or scripts:

```bash
# 1. Prepare raw exports for ASReview + PRISMA 2020 report
ris-bridge prepare \
  examples/pubmed_sample.txt \
  examples/scopus_sample.ris \
  examples/scielo_sample.ris \
  examples/lilacs_sample.ris \
  -o asreview_ready.ris \
  --prisma-md prisma_report.md \
  --prisma-json prisma_report.json \
  --audit-csv duplicates_audit.csv

# 2. Convert ASReview export back to Zotero tags
ris-bridge to-zotero examples/asreview_export_sample.ris -o zotero_ready.ris

# 3. Inspect encoding, dialect, and missing fields of any file
ris-bridge inspect examples/lilacs_sample.ris
```

You can override automatic source detection with `source:path` (e.g. `lilacs:export.ris`).

### Example PRISMA 2020 output (on `examples/`)

| Database | Identified (n) | Duplicates Removed (n) | Retained (n) |
| --- | ---: | ---: | ---: |
| PUBMED | 152 | 54 | 98 |
| SCOPUS | 100 | 2 | 98 |
| SCIELO | 50 | 1 | 49 |
| LILACS | 20 | 1 | 19 |
| **Total** | **322** | **58** | **264** |

The sample exports in `examples/` (including `pubmed_pmid_sample.txt` for testing direct PMID list fetching) and the search queries used to collect them (topic: *Inequities in access to primary health care in Brazil*) are documented in [examples/search_strategies.md](examples/search_strategies.md).

---

## Development & Tests

```bash
git clone https://github.com/guircayres/ris-bridge.git
cd ris-bridge
pip install -e ".[dev]"
pytest -v
```

## Citation & License

Citation metadata is in [CITATION.cff](CITATION.cff). Released under the [MIT License](LICENSE).

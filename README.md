# Vritti Talent Intelligence

A local résumé review tool for recruiters. Upload text-based PDFs, run extraction in batches, compare suggestions with source text, and save reviewed profiles for search and Excel export.

## Run locally on macOS

Open a terminal in the extracted Vritti-Portfolio directory. Install Python 3.11 or newer and Ollama, then open Ollama. Run the following commands from this folder.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
ollama pull qwen2.5:3b
.venv/bin/python -m streamlit run app.py --server.address 127.0.0.1
```

Select **Use fictional samples**, then **Run batch extraction**. Review the name, phone, email, current or last company, designation and highest qualification. Save each record before switching files. Search **Saved candidates** and export the visible rows. The first run starts with an empty database.

## Architecture

```mermaid
flowchart TD
  A[PDF upload] --> B[PyMuPDF text and layout]
  B --> C[Rule extraction]
  B --> D[Local Ollama and schema validation]
  C --> E[Compare fields]
  D --> E
  E --> F[Recruiter review]
  F --> G[SQLite]
  G --> H[Search and Excel export]
```

- app.py provides the Streamlit interface. logo.jpg contains the company branding.
- extraction.py handles layout, sequential batch processing, review flags and fallback. Successful model responses supply the draft, including blank fields. If the model call fails, rules supply a flagged draft.
- core.py defines the Pydantic schemas, model request, baseline rules, database operations and Excel writer.
- SHA-256 identifies identical PDF bytes. Different versions of one person's résumé can still produce separate records.

## Evaluation

```bash
.venv/bin/python -m unittest
.venv/bin/python benchmark.py --rules-only
.venv/bin/python benchmark.py
```

The benchmark creates its own folder with 18 fictional PDFs across six templates and an Excel report. Two examples are included in samples. The report compares normalized values before manual editing. Phone comparisons use digits, degree comparisons ignore dots and spaces, and a correctly empty field earns credit.

| Method | Fields correct | All six correct |
|---|---:|---:|
| Rules | 88/108 | 9/18 |
| Qwen 2.5 3B | 108/108 | 18/18 |
| AI-first review | 108/108 | 18/18 |

Historical V9 run on an 8 GB MacBook Air M1. The AI-first pipeline averaged 3.222 seconds per PDF including parsing, with nine PDFs flagged and zero fallbacks. The two AI rows share predictions. The earlier V8 hybrid scored 104/108 on this same set. The revised logic was evaluated on reused examples, so the results do not establish accuracy on unseen real résumés. The packaged interface uses the V9 extraction logic.

## Limits and data handling

Text-based unlocked PDFs only, up to 20 pages. Scans require external OCR. Columns, dates and job history can be ambiguous. A flag signals a review prompt. Even an unflagged field can be incorrect. The app supports data entry and leaves hiring decisions to people.

Run locally. The app sends extracted text to Ollama on loopback. The SQLite database and exported spreadsheets contain readable candidate information. Keep them private. This demo has no authentication or access controls for shared hosting. The Git allowlist covers only demo files. Check staged files before publishing, and use the company logo only with authorization.

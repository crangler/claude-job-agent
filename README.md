>[!NOTE]
>This branch is the first iteration that was primarily generated using Claude Code.
>It uses command line arugments and has no UI.
>Keeping for reference.

# 🤖 Personal Job Search Agent

An AI-powered job search agent that scrapes listings, scores them against your resume, and writes tailored cover letters — all from one command.

---

## Features

- **Scrapes** job listings from LinkedIn, Indeed, Glassdoor, and ZipRecruiter via `jobspy`
- **Matches** each job to your resume using Claude AI (scored 0–100%)
- **Generates** personalized cover letters for your top matches
- **Saves** everything to a results folder: a ranked CSV + individual cover letter files

---

## Setup

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Set your Anthropic API key

```bash
# macOS / Linux
# Optional - terminal outside virtual environment (e.g. .venv) for Claude usage
# For this project add key to .env
export ANTHROPIC_API_KEY="sk-ant-..."

# Windows (PowerShell)
$env:ANTHROPIC_API_KEY = "sk-ant-..."
```

Get your key at: https://console.anthropic.com

### 3. Add your resume

Place your resume PDF in data folder that is excluded from repo. `resume.pdf` in `data` folder.

---

## Usage

```bash
python main.py --keywords "data scientist" --location "New York" --resume data/resume.pdf
```

### All Options

| Flag | Default | Description |
|---|---|---|
| `--keywords` | *(required)* | Job title or keywords |
| `--location` | `Remote` | City/state or "Remote" |
| `--resume` | *(required)* | Path to your resume PDF |
| `--top` | `5` | Number of cover letters to generate |
| `--results` | `20` | Number of jobs to scrape |
| `--sites` | `linkedin indeed glassdoor` | Job boards to search |
| `--output` | `results` | Output folder name |

### Examples

```bash
# Search for remote ML engineer roles, generate top 3 cover letters
python main.py --keywords "machine learning engineer" --location "Remote" --resume data/resume.pdf --top 3

# Search LinkedIn and Indeed for product manager jobs in SF, fetch 30 listings
python main.py --keywords "product manager" --location "San Francisco" --resume resume.pdf --sites linkedin indeed --results 30

# Search for UX designer roles, save output to a custom folder
python main.py --keywords "UX designer" --location "Austin" --resume resume.pdf --output ux_jobs_2024
```

---

## Output

After running, your `results/` folder will contain:

```
results/
├── job_matches.csv          ← All jobs ranked by match score
└── cover_letters/
    ├── 01_google_data_scientist.txt
    ├── 02_meta_ml_engineer.txt
    └── ...
```

Each cover letter file includes the job details, apply link, match score, and the generated letter.

---

## Project Structure

```
job_search_agent/
├── main.py           # Orchestrator — runs the full pipeline
├── scraper.py        # Job search via jobspy
├── resume_parser.py  # PDF text extraction via pdfplumber
├── matcher.py        # Resume ↔ job matching via Claude
├── cover_letter.py   # Cover letter generation via Claude
├── output.py         # Save CSV + cover letter files
├── requirements.txt
└── README.md
```

---

## Tips

- **Better matches**: Make sure your resume PDF is text-based (not a scanned image). If text extraction fails, try exporting your resume from Word or Google Docs as PDF.
- **Rate limits**: If you hit API rate limits, reduce `--results` or add a small delay in `matcher.py`.
- **Scanned PDFs**: If your resume is image-only, install `pytesseract` and `pdf2image` and use the OCR snippet in `resume_parser.py`.
- **Cost**: Each run uses Claude API calls (1 per job for matching + 1 per top job for cover letters). With 20 jobs and 5 cover letters, that's ~25 API calls, typically costing a few cents.

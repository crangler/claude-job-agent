"""
output.py — Save job matches and cover letters to disk.
"""

import os
import re
from typing import List, Dict
from pathlib import Path
import pandas as pd


def save_results(all_jobs: List[Dict], top_jobs: List[Dict], output_dir: str) -> str:
    """
    Save:
      - All ranked job matches → job_matches.csv
      - Top job cover letters → cover_letters/<rank>_<company>_<title>.txt

    Returns the output directory path.
    """
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    covers_dir = out / "cover_letters"
    covers_dir.mkdir(exist_ok=True)

    # Save all matches to CSV
    csv_cols = [
        "match_score", "recommendation", "title", "company", "location",
        "job_type", "salary_min", "salary_max", "date_posted",
        "site", "job_url", "match_summary", "strengths", "gaps"
    ]
    rows = []
    for job in all_jobs:
        row = {col: job.get(col, "") for col in csv_cols}
        # Flatten lists
        if isinstance(row.get("strengths"), list):
            row["strengths"] = "; ".join(row["strengths"])
        if isinstance(row.get("gaps"), list):
            row["gaps"] = "; ".join(row["gaps"])
        rows.append(row)

    df = pd.DataFrame(rows, columns=csv_cols)
    csv_path = out / "job_matches.csv"
    df.to_csv(csv_path, index=False)

    # Save cover letters
    for i, job in enumerate(top_jobs, 1):
        cover_letter = job.get("cover_letter", "")
        if not cover_letter:
            continue

        company = _slugify(job.get("company", "company"))
        title = _slugify(job.get("title", "role"))
        filename = f"{i:02d}_{company}_{title}.txt"
        filepath = covers_dir / filename

        header = (
            f"JOB APPLICATION — COVER LETTER\n"
            f"{'=' * 50}\n"
            f"Position:    {job.get('title', '')}\n"
            f"Company:     {job.get('company', '')}\n"
            f"Location:    {job.get('location', '')}\n"
            f"Match Score: {job.get('match_score', '')}%\n"
            f"Apply At:    {job.get('job_url', '')}\n"
            f"{'=' * 50}\n\n"
        )

        with open(filepath, "w", encoding="utf-8") as f:
            f.write(header + cover_letter)

    return str(out.resolve())


def _slugify(text: str) -> str:
    """Convert text to a safe filename slug."""
    text = text.lower()
    text = re.sub(r"[^\w\s-]", "", text)
    text = re.sub(r"[\s_-]+", "_", text)
    return text[:30].strip("_")

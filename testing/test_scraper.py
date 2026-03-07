"""
scraper.py — Search and scrape job listings using jobspy.

jobspy scrapes LinkedIn, Indeed, Glassdoor, ZipRecruiter, and more
without needing individual API keys.

Install: pip install jobspy
"""

from typing import List, Dict
import pandas as pd
import argparse
from pathlib import Path

# jobspy is the key library here
try:
    from jobspy import scrape_jobs
    JOBSPY_AVAILABLE = True
except ImportError:
    JOBSPY_AVAILABLE = False


def search_jobs(
    keywords: str,
    country: str,
    location: str,
    sites: List[str] = None,
    results_wanted: int = 20,
    hours_old: int = 72,
) -> List[Dict]:
    """
    Search for jobs across multiple job boards.

    Args:
        keywords: Job title or keywords, e.g. "data scientist"
        location: City/state or "Remote"
        sites: List of job sites to search. Options: linkedin, indeed, glassdoor, zip_recruiter, google
        results_wanted: Number of job results to fetch
        hours_old: Only return jobs posted within this many hours

    Returns:
        List of job dicts with keys: title, company, location, description, job_url, date_posted
    """
    if sites is None:
        sites = ["linkedin", "indeed", "glassdoor"]

    if not JOBSPY_AVAILABLE:
        raise ImportError(
            "jobspy is not installed. Run: pip install jobspy"
        )

    print(f"  Searching {', '.join(sites)} for '{keywords}' in '{location}'...")

    df: pd.DataFrame = scrape_jobs(
        site_name=sites,
        search_term=keywords,
        location=location,
        results_wanted=results_wanted,
        hours_old=hours_old,
        country_indeed=country,         # Change if needed - make into list for supported countries 
        linkedin_fetch_description=True,  # Fetch full descriptions from LinkedIn
    )

    if df.empty:
        return []

    # Normalize to a clean list of dicts
    jobs = []
    for _, row in df.iterrows():
        job = {
            "title": _safe_str(row.get("title")),
            "company": _safe_str(row.get("company")),
            "location": _safe_str(row.get("location")),
            "description": _safe_str(row.get("description")),
            "job_url": _safe_str(row.get("job_url")),
            "date_posted": _safe_str(row.get("date_posted")),
            "site": _safe_str(row.get("site")),
            "salary_min": _safe_str(row.get("min_amount")),
            "salary_max": _safe_str(row.get("max_amount")),
            "salary_currency": _safe_str(row.get("currency")),
            "job_type": _safe_str(row.get("job_type")),
        }
        # Skip jobs with no description (can't match)
        if job["description"] and len(job["description"]) > 50:
            jobs.append(job)

    print(f"  Found {len(jobs)} jobs with descriptions.")
    return jobs


def _safe_str(value) -> str:
    """Convert any value to a clean string, handling NaN and None."""
    if value is None:
        return ""
    try:
        import math
        if isinstance(value, float) and math.isnan(value):
            return ""
    except Exception:
        pass
    return str(value).strip()

parser = argparse.ArgumentParser(description="AI-powered personal job search agent")
parser.add_argument("--keywords", required=True, help='Job search keywords, e.g. "data scientist"')
parser.add_argument("--location", default="Remote", help='Job location, e.g. "New York" or "Remote"')
parser.add_argument("--resume", required=True, help="Path to your resume PDF")
parser.add_argument("--top", type=int, default=5, help="Number of top matches to generate cover letters for (default: 5)")
parser.add_argument("--results", type=int, default=2, help="Number of job listings to scrape (default: 20)")
parser.add_argument("--sites", nargs="+", default=["linkedin", "indeed", "glassdoor"],
                    help="Job sites to search (default: linkedin indeed glassdoor)")
parser.add_argument("--output", default="results", help="Output folder for results (default: ./results)")
parser.add_argument("--country", default="Canada", help="Country for Indeed searches (default: Canada)")
args = parser.parse_args()


jobs = search_jobs(
        keywords=args.keywords,
        country=args.country,
        location=args.location,
        sites=args.sites,
        results_wanted=args.results
    )

print(f"[green]✓[/green] Found {len(jobs)} job listings")

print(jobs[0].description)
"""
scraper.py — Search and scrape job listings using jobspy.

jobspy scrapes LinkedIn, Indeed, Glassdoor, ZipRecruiter, and more
without needing individual API keys.

Install: pip install jobspy
"""

from typing import List, Dict
import pandas as pd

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
    is_remote: bool = False,
    linkedin_fetch_description: bool = True,
    proxies: List[str] = None,
    distance: int = 50,
    job_type: str = None,
    easy_apply: bool = None,
    description_format: str = "markdown",
    user_agent: str = None,
    google_search_term: str = None,
) -> List[Dict]:
    """
    Search for jobs across multiple job boards.

    Args:
        keywords: Job title or keywords, e.g. "data scientist"
        country: Country for Indeed/Glassdoor searches, e.g. "Canada", "USA"
        location: City/state or "Remote"
        sites: List of job sites to search. Options: linkedin, indeed, glassdoor, zip_recruiter, google, bayt, bdjobs
        results_wanted: Number of job results to fetch per site
        hours_old: Only return jobs posted within this many hours (not combinable with job_type/is_remote on Indeed)
        is_remote: Filter for remote positions only
        linkedin_fetch_description: Fetch full descriptions from LinkedIn (slower)
        proxies: List of proxies in format ['user:pass@host:port', 'localhost']
        distance: Distance in miles from location (default 50)
        job_type: One of: fulltime, parttime, internship, contract
        easy_apply: Filter for jobs with easy apply (hosted on job board site)
        description_format: Format of job descriptions: "markdown" or "html"
        user_agent: Override the default user agent string
        google_search_term: Search term specifically for Google Jobs (the only filter param for Google)

    Returns:
        List of job dicts with keys: title, company, location, description, job_url, date_posted, and more
    """
    if sites is None:
        sites = ["linkedin", "indeed", "glassdoor"]

    if not JOBSPY_AVAILABLE:
        raise ImportError(
            "jobspy is not installed. Run: pip install jobspy"
        )

    print(f"  Searching {', '.join(sites)} for '{keywords}' in '{location}'...")

    scrape_kwargs = dict(
        site_name=sites,
        search_term=keywords,
        location=location,
        results_wanted=results_wanted,
        hours_old=hours_old,
        is_remote=is_remote,
        country_indeed=country,
        linkedin_fetch_description=linkedin_fetch_description,
        proxies=proxies,
        distance=distance,
        description_format=description_format,
    )
    if job_type is not None:
        scrape_kwargs["job_type"] = job_type
    if easy_apply is not None:
        scrape_kwargs["easy_apply"] = easy_apply
    if user_agent is not None:
        scrape_kwargs["user_agent"] = user_agent
    if google_search_term is not None:
        scrape_kwargs["google_search_term"] = google_search_term

    df: pd.DataFrame = scrape_jobs(**scrape_kwargs)

    if df.empty:
        return []

    # Normalize to a clean list of dicts
    jobs = []
    for _, row in df.iterrows():
        job = {
            "title": _safe_str(row.get("title")),
            "company": _safe_str(row.get("company")),
            "company_url": _safe_str(row.get("company_url")),
            "location": _safe_str(row.get("location")),
            "description": _safe_str(row.get("description")),
            "job_url": _safe_str(row.get("job_url")),
            "date_posted": _safe_str(row.get("date_posted")),
            "site": _safe_str(row.get("site")),
            "job_type": _safe_str(row.get("job_type")),
            "is_remote": _safe_str(row.get("is_remote")),
            "job_function": _safe_str(row.get("job_function")),
            "salary_interval": _safe_str(row.get("interval")),
            "salary_min": _safe_str(row.get("min_amount")),
            "salary_max": _safe_str(row.get("max_amount")),
            "salary_currency": _safe_str(row.get("currency")),
            "salary_source": _safe_str(row.get("salary_source")),
            "emails": _safe_str(row.get("emails")),
            # LinkedIn specific
            "job_level": _safe_str(row.get("job_level")),
            # LinkedIn & Indeed specific
            "company_industry": _safe_str(row.get("company_industry")),
            # Indeed specific
            "company_country": _safe_str(row.get("company_country")),
            "company_addresses": _safe_str(row.get("company_addresses")),
            "company_employees_label": _safe_str(row.get("company_employees_label")),
            "company_revenue_label": _safe_str(row.get("company_revenue_label")),
            "company_description": _safe_str(row.get("company_description")),
            "company_logo": _safe_str(row.get("company_logo")),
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

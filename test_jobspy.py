import csv
from jobspy import scrape_jobs

jobs = scrape_jobs(
    #site_name=["indeed", "linkedin", "glassdoor", "google"], # "glassdoor", "bayt", "naukri", "bdjobs"
    site_name=["linkedin"],
    search_term="Solutions Consultant",
    google_search_term="Solutions Consultant jobs near Toronto, ON since yesterday",
    location="Toronto, Ontario",
    is_remote=True,
    country_indeed="Canada",
    results_wanted=2,
    hours_old=72,
    linkedin_fetch_description=True,
    # linkedin_fetch_description=True # gets more info such as description, direct job url (slower)
    # proxies=["208.195.175.46:65095", "208.195.175.45:65095", "localhost"],
)
print(f"Found {len(jobs)} jobs")
print(jobs.head())
jobs.to_csv("jobs.csv", quoting=csv.QUOTE_NONNUMERIC, escapechar="\\", index=False) # to_excel



    
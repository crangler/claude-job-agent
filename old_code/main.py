"""
Job Search Agent — Main Orchestrator
Usage:
    python main.py --keywords "data scientist" --location "New York" --resume data\resume.pdf
    python main.py --keywords "software engineer" --location "Remote" --resume data\resume.pdf --top 5
"""

import argparse
import os
from pathlib import Path

from scraper import search_jobs
from matcher import match_jobs_to_resume
from cover_letter import generate_cover_letters
from resume_parser import extract_resume_text
from output import save_results
from rich.console import Console
from rich.table import Table
from rich import print as rprint

console = Console()


def main():
    parser = argparse.ArgumentParser(description="AI-powered personal job search agent")
    parser.add_argument("--keywords", required=True, help='Job search keywords, e.g. "data scientist"')
    parser.add_argument("--location", default="Remote", help='Job location, e.g. "New York" or "Remote"')
    parser.add_argument("--resume", required=True, help="Path to your resume PDF")
    parser.add_argument("--top", type=int, default=5, help="Number of top matches to generate cover letters for (default: 5)")
    parser.add_argument("--results", type=int, default=20, help="Number of job listings to scrape (default: 20)")
    parser.add_argument("--sites", nargs="+", default=["linkedin", "indeed", "glassdoor"],
                        help="Job sites to search (default: linkedin indeed glassdoor)")
    parser.add_argument("--output", default="results", help="Output folder for results (default: ./results)")
    parser.add_argument("--country", default="Canada", help="Country for Indeed searches (default: Canada)")
    args = parser.parse_args()

    # Validate resume file
    resume_path = Path(args.resume)
    if not resume_path.exists():
        console.print(f"[red]Error: Resume file not found: {resume_path}[/red]")
        return

    console.rule("[bold blue]🤖 Job Search Agent[/bold blue]")

    # Step 1: Parse resume
    console.print("\n[bold cyan]Step 1/4:[/bold cyan] Parsing your resume...")
    resume_text = extract_resume_text(str(resume_path))
    console.print(f"[green]✓[/green] Resume loaded ({len(resume_text)} characters)")

    # Step 2: Search for jobs
    console.print(f"\n[bold cyan]Step 2/4:[/bold cyan] Searching for [bold]{args.keywords}[/bold] jobs in [bold]{args.location}[/bold]...")
    jobs = search_jobs(
        keywords=args.keywords,
        country=args.country,
        location=args.location,
        sites=args.sites,
        results_wanted=args.results
    )
    console.print(f"[green]✓[/green] Found {len(jobs)} job listings")

    if not jobs:
        console.print("[yellow]No jobs found. Try different keywords or location.[/yellow]")
        return

    # Step 3: Match jobs to resume
    console.print(f"\n[bold cyan]Step 3/4:[/bold cyan] Matching jobs to your resume with AI...")
    matched_jobs = match_jobs_to_resume(jobs, resume_text)

    # Sort by score
    matched_jobs.sort(key=lambda x: x.get("match_score", 0), reverse=True)

    # Display results table
    table = Table(title="Job Match Results", show_lines=True)
    table.add_column("Rank", style="bold", width=5)
    table.add_column("Score", style="bold green", width=7)
    table.add_column("Title", width=30)
    table.add_column("Company", width=20)
    table.add_column("Location", width=20)
    table.add_column("Key Insight", width=40)

    for i, job in enumerate(matched_jobs[:15], 1):
        score = job.get("match_score", 0)
        color = "green" if score >= 75 else "yellow" if score >= 50 else "red"
        table.add_row(
            str(i),
            f"[{color}]{score}%[/{color}]",
            job.get("title", "N/A")[:30],
            job.get("company", "N/A")[:20],
            job.get("location", "N/A")[:20],
            job.get("match_summary", "")[:40]
        )

    console.print(table)

    # Step 4: Generate cover letters for top N matches
    top_jobs = matched_jobs[:args.top]
    console.print(f"\n[bold cyan]Step 4/4:[/bold cyan] Generating cover letters for top {len(top_jobs)} matches...")
    top_jobs = generate_cover_letters(top_jobs, resume_text)
    console.print(f"[green]✓[/green] Cover letters generated")

    # Save results
    output_path = save_results(matched_jobs, top_jobs, args.output)
    console.print(f"\n[bold green]✅ Done![/bold green] Results saved to [bold]{output_path}[/bold]")
    console.print("  • [cyan]job_matches.csv[/cyan] — All ranked job matches")
    console.print("  • [cyan]cover_letters/[/cyan] — Individual cover letter .txt files")


if __name__ == "__main__":
    main()

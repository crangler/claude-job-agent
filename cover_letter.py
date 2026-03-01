"""
cover_letter.py — Generate tailored cover letters using Claude.
"""

import os
from typing import List, Dict
import anthropic
from rich.progress import track

client = anthropic.Anthropic(api_key=os.environ.get("ANTHROPIC_API_KEY"))

COVER_LETTER_SYSTEM = """You are an expert career coach who writes compelling, 
personalized cover letters. Write in a confident, professional tone. 
Be specific to the role and company. Avoid generic filler phrases like 
'I am excited to apply' or 'I believe I am a strong candidate'. 
Keep the letter to 3-4 focused paragraphs."""

COVER_LETTER_TEMPLATE = """Write a tailored cover letter for this job application.

=== CANDIDATE RESUME ===
{resume}

=== JOB DETAILS ===
Job Title: {title}
Company: {company}
Location: {location}
Job Description:
{description}

=== MATCH ANALYSIS ===
Match Score: {match_score}%
Key Strengths: {strengths}
Gaps to address: {gaps}

Instructions:
- Open with a strong hook specific to this company/role
- Highlight 2-3 concrete achievements from the resume that directly match the job requirements
- Briefly and positively address any gaps if relevant
- Close with a clear call to action
- Do NOT include a date or address header — just start with "Dear Hiring Manager,"
- Keep it to 3-4 paragraphs
"""


def generate_cover_letters(jobs: List[Dict], resume_text: str) -> List[Dict]:
    """
    Generate a tailored cover letter for each job in the list.
    Adds a 'cover_letter' key to each job dict.
    """
    resume_snippet = resume_text[:3000] if len(resume_text) > 3000 else resume_text

    for job in track(jobs, description="[cyan]Writing cover letters..."):
        try:
            cover_letter = _generate_cover_letter(job, resume_snippet)
            job["cover_letter"] = cover_letter
        except Exception as e:
            print(f"  Warning: Could not generate cover letter for '{job.get('title')}' — {e}")
            job["cover_letter"] = "Error generating cover letter."

    return jobs


def _generate_cover_letter(job: Dict, resume_text: str) -> str:
    """Call Claude to generate a cover letter for one job."""
    prompt = COVER_LETTER_TEMPLATE.format(
        resume=resume_text,
        title=job.get("title", ""),
        company=job.get("company", ""),
        location=job.get("location", ""),
        description=job.get("description", "")[:2000],
        match_score=job.get("match_score", "N/A"),
        strengths=", ".join(job.get("strengths", [])),
        gaps=", ".join(job.get("gaps", [])),
    )

    response = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=1024,
        system=COVER_LETTER_SYSTEM,
        messages=[{"role": "user", "content": prompt}],
    )

    return response.content[0].text.strip()

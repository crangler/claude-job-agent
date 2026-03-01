"""
matcher.py — Score job listings against your resume using Claude.
"""

import json
import os
from typing import List, Dict
import anthropic
from rich.progress import track
from dotenv import load_dotenv

#client = anthropic.Anthropic(api_key=os.environ.get("ANTHROPIC_API_KEY"))
# Load the environment variables from the .env file
load_dotenv()

# The Anthropic client automatically picks up the ANTHROPIC_API_KEY
client = anthropic.Anthropic()

MATCH_SYSTEM_PROMPT = """You are an expert career coach and recruiter.
Your job is to evaluate how well a candidate's resume matches a job description.
Always respond with valid JSON only — no extra text, no markdown fences."""

MATCH_USER_TEMPLATE = """
Evaluate how well this candidate matches this job.

=== RESUME ===
{resume}

=== JOB POSTING ===
Title: {title}
Company: {company}
Location: {location}
Description:
{description}

Respond with this exact JSON structure:
{{
  "match_score": <integer 0-100>,
  "match_summary": "<one sentence explaining the fit>",
  "strengths": ["<strength 1>", "<strength 2>", "<strength 3>"],
  "gaps": ["<gap 1>", "<gap 2>"],
  "recommendation": "<Apply Strongly | Apply | Consider | Skip>"
}}
"""


def match_jobs_to_resume(jobs: List[Dict], resume_text: str) -> List[Dict]:
    """
    Score each job against the resume using Claude.
    Adds match_score, match_summary, strengths, gaps, and recommendation to each job dict.
    """
    # Truncate resume if very long (keep ~3000 chars to stay within token limits per call)
    resume_snippet = resume_text[:3000] if len(resume_text) > 3000 else resume_text

    matched = []
    for job in track(jobs, description="[cyan]Matching jobs..."):
        try:
            result = _score_job(job, resume_snippet)
            job.update(result)
        except Exception as e:
            print(f"  Warning: Could not score '{job.get('title')}' — {e}")
            job["match_score"] = 0
            job["match_summary"] = "Could not score"
            job["strengths"] = []
            job["gaps"] = []
            job["recommendation"] = "Unknown"
        matched.append(job)

    return matched


def _score_job(job: Dict, resume_text: str) -> Dict:
    """Call Claude to score a single job against the resume."""
    prompt = MATCH_USER_TEMPLATE.format(
        resume=resume_text,
        title=job.get("title", ""),
        company=job.get("company", ""),
        location=job.get("location", ""),
        description=job.get("description", "")[:2000],  # Truncate long JDs
    )
    # Check the key
    #print(os.environ.get("ANTHROPIC_API_KEY"))
    response = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=512,
        system=MATCH_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": prompt}],
    )

    raw = response.content[0].text.strip()

    # Strip markdown fences if present
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
    raw = raw.strip("` \n")

    return json.loads(raw)

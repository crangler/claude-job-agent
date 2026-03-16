"""
resume_parser.py — Extract text from a PDF resume using pdfplumber
"""

import pdfplumber


def extract_resume_text(pdf_path: str) -> str:
    """
    Extract all text from a PDF resume.
    Returns a single string with all page text concatenated.
    """
    text = ""
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            page_text = page.extract_text()
            if page_text:
                text += page_text + "\n"
    
    if not text.strip():
        raise ValueError(
            f"Could not extract text from '{pdf_path}'. "
            "The PDF may be image-based (scanned). "
            "Try converting it to a text-based PDF first."
        )
    
    return text.strip()

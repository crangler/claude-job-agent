import pdfplumber

"""
Extract all text from a PDF resume.
Returns a single string with all page text concatenated.

The matcher.py only allows 3000 characters!


"""
pdf_path = "data/resume2026.pdf"
text = ""
with pdfplumber.open(pdf_path) as pdf:
    for page in pdf.pages:
        page_text = page.extract_text()
        if page_text:
            text += page_text + "\n"

print(f"Text length: { len(text)}")
print(text)
print('##############')
print(text.strip())
print(f"Text length: { len(text)}")
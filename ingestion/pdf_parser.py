import re, json
import os
import fitz # PyMuPDF — pip install pymupdf
from openai import OpenAI
from db.database import OPENAI_API_KEY, LLM_MODEL

client = OpenAI(api_key=OPENAI_API_KEY)

SECTION_KEYWORDS = [
    "abstract", "introduction", "background", "related work",
    "methodology", "methods", "approach", "proposed",
    "experiments", "experimental", "results", "evaluation",
    "discussion", "conclusion", "conclusions", "future",
    "references", "acknowledgements", "appendix",
    "model", "architecture", "training", "attention",
    "encoder", "decoder", "dataset", "transformer"
]

def detect_section(line: str) -> str | None:
    line = line.strip()
    if not line or len(line) > 80 or line.endswith('.'):
        return None
    clean = re.sub(r'^[\d\.\s]+', '', line.lower()).strip()
    for kw in SECTION_KEYWORDS:
        if clean.startswith(kw):
            return kw.capitalize()
    return None

def is_bad_line(line: str) -> bool:
    """Filters out garbled, reversed, or artifact lines."""
    line = line.strip()
    if len(line) < 4: return True
    if re.match(r'^\d+$', line): return True # page numbers
    # Catches reversed ML tokens: dap=pad, eos, soe=eos, naciremA=American
    if re.search(r'\b(dap|eos|sos|soe|bos|nacirem|ytirojam|tirips)\b', line, re.I):
        return True
    # Catches <SOE>, <pad>, >dap< etc.
    if re.search(r'[<>][a-zA-Z]{2,5}[<>]', line): return True
    words = line.split()
    if len(words) >= 5:
        short = sum(1 for w in words if len(w) <= 3)
        if short / len(words) > 0.60: return True
    return False

def is_visualization_page(page) -> bool:
    """
    Detects pages that are attention/saliency visualizations.
    These pages contain real English words (sentence tokens used as
    axis labels in heatmaps) but are not body text — they're figure pages.

    Two signals:
    1. The page contains "Attention Visualizations" or "Attention Heads"
     as a title (common in transformer/NLP papers)
    2. The text is mostly very short sentences with lots of repeated words
     (token labels repeated on both axes of the attention matrix)
    """
    raw = page.get_text("text").strip()

    # Signal 1: Page title contains visualization keywords
    visualization_titles = [
        "attention visualizations",
        "attention heads",
        "input-input layer",
        "encoder-decoder layer",
        "full attentions for head",
        "isolated attentions",
    ]
    raw_lower = raw.lower()
    if any(title in raw_lower for title in visualization_titles):
        return True
    
    # Signal 2: Very high word repetition (axis labels repeat on both axes)
    # In a 20x20 attention matrix, each token appears ~20 times
    words = [w.lower() for w in raw.split() if len(w) > 3]
    if len(words) > 20:
        unique = len(set(words))
        repetition_ratio = unique / len(words)
        # If fewer than 20% of words are unique, it's a repetitive label page
        if repetition_ratio < 0.20:
            return True

    return False



def extract_page_text_pymupdf(page, textpage=None) -> str:
    """
    Extracts clean text from one page using PyMuPDF's block extraction.

    PyMuPDF reads text at the character level with font flags.
    We use get_text("blocks") which gives us pre-grouped text blocks
    with correct spacing already applied — no regex needed.

    Each block = a paragraph or text group with (x0, y0, x1, y1, text, ...)
    We sort blocks top-to-bottom, filter bad lines, join with spaces.
    """
    # get_text("blocks") returns list of (x0,y0,x1,y1,text,block_no,block_type)
    # block_type 0 = text, 1 = image — we only want text blocks
    blocks = page.get_text("blocks", textpage=textpage)

    # Sort blocks by vertical position (y0) top to bottom
    text_blocks = sorted(
        [b for b in blocks if b[6] == 0], # type 0 = text
        key=lambda b: b[1] # sort by y0 (top)
    )

    good_lines = []
    for block in text_blocks:
        block_text = block[4] # text is at index 4
        # Split block into individual lines
        for line in block_text.split('\n'):
            line = line.strip()
            if line and not is_bad_line(line):
                good_lines.append(line)

    return ' '.join(good_lines)

def extract_text_with_sections(pdf_path: str) -> list[dict]:
    """
    Opens PDF with PyMuPDF. Reads every page.
    Skips pages where >50% of text blocks are tiny (figure pages).
    Returns list of {page, section, text} dicts.
    """
    pages = []
    current_section = "Introduction"

    doc = fitz.open(pdf_path)

    for page_num in range(len(doc)):
        page = doc[page_num]
        ocr_textpage = None
        # Quick check: count how many text characters this page has

        # Figure-only pages have very few characters
        raw_text = page.get_text("text")
        alpha_chars = sum(1 for c in raw_text if c.isalpha())

        if alpha_chars < 150:
            if os.getenv("PDF_OCR_ENABLED", "").lower() in {"1", "true", "yes"}:
                try:
                    ocr_textpage = page.get_textpage_ocr(
                        language=os.getenv("PDF_OCR_LANGUAGE", "eng"),
                        dpi=300
                    )
                except RuntimeError as exc:
                    doc.close()
                    raise RuntimeError(
                        "PDF OCR failed. Install Tesseract OCR and set PDF_OCR_ENABLED=true."
                    ) from exc
                raw_text = page.get_text("text", textpage=ocr_textpage)
                alpha_chars = sum(1 for c in raw_text if c.isalpha())
            if alpha_chars < 150:
                print(f" Skipping figure/sparse page {page_num + 1}")
                continue

        if is_visualization_page(page):

            print(f" Skipping visualization page {page_num + 1}")

            continue

        # Detect section headings from raw lines
        for line in raw_text.split('\n'):
            detected = detect_section(line)
            if detected:
                current_section = detected

        # Extract clean text using block-level extraction
        cleaned = extract_page_text_pymupdf(page, textpage=ocr_textpage)

        if len(cleaned.strip()) < 80:
            continue

        pages.append({
            "page": page_num + 1,
            "section": current_section,
            "text": cleaned
        })

    doc.close()
    return pages

def extract_metadata_with_llm(first_page_text: str) -> dict:
    prompt = f"""Extract metadata from this research paper's first page.
Return ONLY valid JSON with keys:
title, authors (array of strings), year (integer),
abstract (string max 400 chars), journal (string or null), doi (string or null).

Text: {first_page_text[:3000]}"""
    resp = client.chat.completions.create(
        model=LLM_MODEL,
        messages=[{"role": "user", "content": prompt}],
        response_format={"type": "json_object"}
    )
    return json.loads(resp.choices[0].message.content)

def parse_pdf(pdf_path: str) -> dict:
    """Main entry point — call this to process any PDF."""
    print(f"Parsing PDF: {pdf_path}")
    pages = extract_text_with_sections(pdf_path)
    if not pages:
        raise ValueError(f"No usable text found in {pdf_path}")
    print(f"Extracted {len(pages)} pages with clean text")
    metadata = extract_metadata_with_llm(pages[0]["text"])
    print(f"Found paper: {metadata.get('title', 'Unknown')}")
    return {"metadata": metadata, "pages": pages, "total_pages": len(pages)}


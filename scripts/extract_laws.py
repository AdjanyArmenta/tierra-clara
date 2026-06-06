#!/usr/bin/env python3.11
"""
Extract and clean text from regulatory PDF source files.

Reads:  data/raw_laws/pdf/{law_code}.pdf
Writes: data/raw_laws/txt/{law_code}.txt

Run once per PDF update:
    python3.11 scripts/extract_laws.py
"""
import re
import sys
from collections import Counter
from pathlib import Path

import pypdf

ROOT = Path(__file__).parent.parent
PDF_DIR = ROOT / "data" / "raw_laws" / "pdf"
TXT_DIR = ROOT / "data" / "raw_laws" / "txt"

LAW_FILES: dict[str, str] = {
    "convenio_169_oit": "Convenio169.pdf",
    "ley_agraria": "Ley-Agraria.pdf",
    "ley_industria_electrica": "Ley-Industria-Electrica.pdf",
    "reglamento_ley_industria_electrica": "Reg_LIE.pdf",
    "lgeepa": "LGEEPA.pdf",
}

_PAGE_NUMBER_RE = re.compile(r"^\s*\d+\s*$|^\s*\d+\s+de\s+\d+\s*$")
_EXCESS_BLANKS_RE = re.compile(r"\n{3,}")


def _detect_boilerplate(pages: list[str], threshold: float = 0.4) -> set[str]:
    """Return lines that appear on more than `threshold` fraction of pages.

    Headers/footers appear on nearly every page; article text appears once.
    A threshold of 0.4 catches repeated institutional bylines without
    risking real content (no legal sentence repeats on 40%+ of pages).
    """
    line_counts: Counter[str] = Counter()
    for page_text in pages:
        seen_this_page: set[str] = set()
        for line in page_text.splitlines():
            stripped = line.strip()
            if stripped and stripped not in seen_this_page:
                line_counts[stripped] += 1
                seen_this_page.add(stripped)

    total = len(pages)
    return {line for line, count in line_counts.items() if count / total >= threshold}


def _clean_page(text: str, boilerplate: set[str]) -> str:
    lines: list[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        if _PAGE_NUMBER_RE.match(stripped):
            continue
        if stripped in boilerplate:
            continue
        lines.append(line)
    return "\n".join(lines)


def extract_law(law_code: str, pdf_filename: str) -> None:
    pdf_path = PDF_DIR / pdf_filename
    if not pdf_path.exists():
        print(f"  [SKIP] {pdf_path} not found", file=sys.stderr)
        return

    reader = pypdf.PdfReader(str(pdf_path))
    pages: list[str] = [page.extract_text() or "" for page in reader.pages]

    boilerplate = _detect_boilerplate(pages)

    cleaned_pages = [_clean_page(p, boilerplate) for p in pages]
    full_text = "\n\n".join(p.strip() for p in cleaned_pages if p.strip())
    full_text = _EXCESS_BLANKS_RE.sub("\n\n", full_text)

    TXT_DIR.mkdir(parents=True, exist_ok=True)
    out_path = TXT_DIR / f"{law_code}.txt"
    out_path.write_text(full_text, encoding="utf-8")

    char_count = len(full_text)
    print(f"  {law_code}: {len(reader.pages)} pages, {char_count:,} chars → {out_path.name}")


def main() -> None:
    print(f"Extracting {len(LAW_FILES)} laws from {PDF_DIR}")
    for law_code, filename in LAW_FILES.items():
        extract_law(law_code, filename)
    print("Done.")


if __name__ == "__main__":
    main()

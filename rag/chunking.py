"""Heading-aware markdown chunking."""

import re


def chunk_markdown(text: str, max_chars: int = 1200) -> list[str]:
    """Split on headings, then pack paragraphs. Each chunk keeps its heading."""
    if max_chars < 1:
        raise ValueError("max_chars must be positive.")

    chunks: list[str] = []
    for section in re.split(r"(?m)^(?=#{1,3} )", text):
        section = section.strip()
        if not section:
            continue
        heading, body = "", section
        if section.startswith("#"):
            heading, _, body = section.partition("\n")
        # A long heading is repeated in every chunk, so leave room for it when
        # splitting oversized paragraphs.
        budget = max(1, max_chars - len(heading) - 1) if heading else max_chars
        current = ""
        for paragraph in re.split(r"\n\s*\n", body.strip()):
            paragraph = paragraph.strip()
            while len(paragraph) > budget:
                cut = paragraph.rfind(" ", 0, budget)
                cut = cut if cut > 0 else budget
                if current:
                    chunks.append(f"{heading}\n{current}".strip())
                    current = ""
                chunks.append(f"{heading}\n{paragraph[:cut]}".strip())
                paragraph = paragraph[cut:].strip()
            if current and len(heading) + len(current) + len(paragraph) + 2 > max_chars:
                chunks.append(f"{heading}\n{current}".strip())
                current = ""
            current = f"{current}\n\n{paragraph}".strip()
        if current:
            chunks.append(f"{heading}\n{current}".strip())
    return chunks

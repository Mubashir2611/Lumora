import re


def build_sources(chunks: list[dict]) -> list[dict]:
    sources = []
    for index, chunk in enumerate(chunks, 1):
        sources.append({
            "number": index,
            "citation": f"[{index}]",
            "title": chunk.get("title") or "Unknown",
            "section": chunk.get("section") or "Unknown",
            "page": chunk.get("page") or "N/A",
            "paper_id": chunk.get("paper_id", ""),
            "source_url": chunk.get("source_url", ""),
            "excerpt": chunk.get("text", ""),
        })
    return sources


def cited_source_numbers(answer: str, source_count: int) -> list[int]:
    cited = {int(number) for number in re.findall(r"\[(\d+)\]", answer)}
    return sorted(number for number in cited if 1 <= number <= source_count)


def invalid_source_numbers(answer: str, source_count: int) -> list[int]:
    cited = {int(number) for number in re.findall(r"\[(\d+)\]", answer)}
    return sorted(number for number in cited if number < 1 or number > source_count)


def citation_warning_message(answer: str, source_count: int) -> str | None:
    if source_count <= 0:
        return None

    invalid = invalid_source_numbers(answer, source_count)
    if invalid:
        markers = ", ".join(f"[{number}]" for number in invalid)
        return f"Unknown citation markers found: {markers}. Review the evidence excerpts."
    if not cited_source_numbers(answer, source_count):
        return "No valid citation markers were found. Review the evidence excerpts."
    return None

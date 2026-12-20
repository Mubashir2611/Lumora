from ingestion.pdf_parser import parse_pdf
r = parse_pdf("test_paper.pdf")
print("Title:", r["metadata"].get("title"))
print("Pages:", r["total_pages"])
import ipaddress
import os
import socket
from html.parser import HTMLParser
from urllib.error import HTTPError
from urllib.parse import urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener
from zipfile import BadZipFile


class _PageTextParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.title_parts = []
        self.description = ""
        self._in_title = False
        self._ignored_depth = 0

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in {"script", "style", "noscript", "svg"}:
            self._ignored_depth += 1
        elif tag == "title":
            self._in_title = True
        elif tag == "meta" and attrs.get("name", "").lower() == "description":
            self.description = attrs.get("content", "")
        elif tag in {"p", "div", "br", "li", "h1", "h2", "h3"}:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in {"script", "style", "noscript", "svg"} and self._ignored_depth:
            self._ignored_depth -= 1
        elif tag == "title":
            self._in_title = False
        elif tag in {"p", "div", "li", "h1", "h2", "h3"}:
            self.parts.append("\n")

    def handle_data(self, data):
        if self._ignored_depth:
            return
        if self._in_title:
            self.title_parts.append(data)
        else:
            self.parts.append(data)


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, file_pointer, code, message, headers, new_url):
        raise HTTPError(request.full_url, code, "Redirects are not followed", headers, file_pointer)


def _validate_public_url(url: str):
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("Use a complete public http:// or https:// URL.")
    if parsed.username or parsed.password:
        raise ValueError("URLs containing credentials are not supported.")
    if len(url) > 500:
        raise ValueError("URLs must be 500 characters or fewer.")
    if parsed.port and parsed.port != (443 if parsed.scheme == "https" else 80):
        raise ValueError("Only standard HTTP and HTTPS ports are supported.")

    addresses = socket.getaddrinfo(parsed.hostname, parsed.port or (443 if parsed.scheme == "https" else 80))
    for address in addresses:
        ip = ipaddress.ip_address(address[4][0])
        if not ip.is_global:
            raise ValueError("Only publicly reachable web pages can be imported.")
    return parsed


def _fetch_page(url: str) -> tuple[str, str, str]:
    parsed = _validate_public_url(url)
    request = Request(url, headers={"User-Agent": "AIResearchAssistant/1.0"})
    opener = build_opener(_NoRedirect())
    with opener.open(request, timeout=15) as response:
        content_type = response.headers.get_content_type()
        if content_type not in {"text/html", "application/xhtml+xml"}:
            raise ValueError("The URL must return an HTML page.")
        raw = response.read(5_000_001)
        if len(raw) > 5_000_000:
            raise ValueError("Web pages larger than 5 MB are not supported.")
        charset = response.headers.get_content_charset() or "utf-8"
    parser = _PageTextParser()
    parser.feed(raw.decode(charset, errors="replace"))
    title = " ".join(" ".join(parser.title_parts).split()) or parsed.hostname or url
    text = " ".join("".join(parser.parts).split())
    if len(text) < 80:
        raise ValueError("Not enough readable text was found on this web page.")
    return title, text, parser.description


def _text_pages(text: str) -> list[dict]:
    normalized = "\n".join(line.strip() for line in text.splitlines() if line.strip())
    if not normalized.strip():
        raise ValueError("No readable text was found in the document.")
    return [{"page": "N/A", "section": "Document", "text": normalized}]


def _normalize_authors(metadata: dict) -> dict:
    authors = metadata.get("authors")
    if isinstance(authors, str):
        metadata["authors"] = [authors] if authors.strip() else []
    elif isinstance(authors, list):
        metadata["authors"] = [str(author).strip() for author in authors if author]
    else:
        metadata["authors"] = []
    return metadata


def parse_document(source: str) -> dict:
    """Parse a PDF, DOCX, TXT, or public web page into the shared ingestion shape."""
    if source.lower().startswith(("http://", "https://")):
        title, text, description = _fetch_page(source)
        pages = _text_pages(text)
        metadata = {"title": title, "authors": [], "year": None,
                    "abstract": description, "journal": None, "doi": None}
        metadata["source_url"] = source
        return {"metadata": metadata, "pages": pages, "total_pages": 1}

    extension = os.path.splitext(source)[1].lower()
    if extension == ".pdf":
        from ingestion.pdf_parser import parse_pdf
        parsed = parse_pdf(source)
        parsed["metadata"] = _normalize_authors(parsed["metadata"])
        return parsed

    if extension == ".txt":
        with open(source, "r", encoding="utf-8-sig") as file:
            text = file.read()
        title = os.path.splitext(os.path.basename(source))[0]
        pages = _text_pages(text)
    elif extension == ".docx":
        try:
            from docx import Document
        except ImportError as exc:
            raise RuntimeError("DOCX support requires python-docx; install it with `pip install python-docx`.") from exc
        from docx.opc.exceptions import PackageNotFoundError
        try:
            document = Document(source)
        except (BadZipFile, PackageNotFoundError) as exc:
            raise ValueError("The uploaded DOCX file is invalid or unreadable.") from exc
        text = "\n".join(paragraph.text for paragraph in document.paragraphs)
        title = os.path.splitext(os.path.basename(source))[0]
        pages = _text_pages(text)
    else:
        raise ValueError("Supported sources are PDF, DOCX, TXT, and public web page URLs.")

    from ingestion.pdf_parser import extract_metadata_with_llm
    metadata = extract_metadata_with_llm(text[:3000])
    metadata["title"] = metadata.get("title") or title
    metadata.setdefault("authors", [])
    metadata.setdefault("year", None)
    metadata.setdefault("abstract", "")
    metadata.setdefault("doi", None)
    metadata = _normalize_authors(metadata)
    return {"metadata": metadata, "pages": pages, "total_pages": len(pages)}

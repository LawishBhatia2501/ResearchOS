"""Public literature connectors. Fetch only fixed endpoints, never user-provided hosts."""

import io
import re
import threading
import time
import zipfile
from urllib.parse import quote, urlsplit
from xml.etree import ElementTree as XML

import docx
import httpx
from bs4 import BeautifulSoup
from pypdf import PdfReader

from .brain import chunks, words

headers = {"User-Agent": "ResearchOS-local/0.1 (educational literature research)"}
arxiv_lock = threading.Lock()
arxiv_last = 0.0


def fetch(url, **params):
    response = httpx.get(url, params=params, headers=headers, timeout=10)
    response.raise_for_status()
    return response


def clean(text):
    return re.sub(r"\s+", " ", text).strip()


def article(title, url, body, kind, year="", author=""):
    body = clean(body)
    if not url.startswith("https://") or not urlsplit(url).netloc or not title or len(body) < 65:
        return []
    return [
        dict(
            title=clean(title)[:260],
            url=url,
            text=t,
            kind=kind,
            year=str(year),
            author=clean(author)[:120],
        )
        for t in list(chunks(body[:4000]))[:5]
        if len(t) > 45
    ]


def wikibooks(q):
    return wiki(q, "en.wikibooks.org", "Wikibooks")


def wiki(q, host="en.wikipedia.org", kind="Wikipedia"):
    r = fetch(
        f"https://{host}/w/api.php",
        action="query",
        format="json",
        generator="search",
        gsrsearch=q,
        gsrlimit=5,
        prop="extracts",
        exintro=1,
        explaintext=1,
        exlimit="max",
        exchars=1200,
        formatversion=2,
    )
    results = []
    for p in r.json().get("query", {}).get("pages", []):
        results += article(
            p["title"],
            f"https://{host}/wiki/" + quote(p["title"].replace(" ", "_")),
            p.get("extract", ""),
            kind,
        )
    return results


def crossref(q):
    r = fetch(
        "https://api.crossref.org/works",
        **{
            "query.bibliographic": q,
            "rows": 7,
            "filter": "has-abstract:true",
            "select": "title,URL,abstract,published,author",
        },
    )
    results = []
    for item in r.json()["message"]["items"]:
        body = BeautifulSoup(item.get("abstract", ""), "html.parser").get_text(" ", strip=True)
        authors = ", ".join(
            (" ".join([a.get("given", ""), a.get("family", "")])).strip()
            for a in item.get("author", [])[:4]
        )
        year = item.get("published", {}).get("date-parts", [[""]])[0]
        results += article(
            (item.get("title") or [""])[0],
            item.get("URL", ""),
            body,
            "Crossref",
            year[0] if year else "",
            authors,
        )
    return results


def arxiv(q):
    global arxiv_last
    query = " AND ".join("all:" + w for w in words(q)[:5])
    if not query:
        return []
    with arxiv_lock:
        time.sleep(max(0, 3 - (time.monotonic() - arxiv_last)))
        arxiv_last = time.monotonic()
        r = fetch("https://export.arxiv.org/api/query", search_query=query, start=0, max_results=6)
    results = []
    for item in XML.fromstring(r.content).findall("{*}entry"):
        authors = ", ".join(x.text or "" for x in item.findall("{*}author/{*}name")[:4])
        results += article(
            item.findtext("{*}title", ""),
            item.findtext("{*}id", "").replace("http://", "https://"),
            item.findtext("{*}summary", ""),
            "arXiv",
            item.findtext("{*}published", "")[:4],
            authors,
        )
    return results


def extract(name, raw):
    ext = name.rsplit(".", 1)[-1].lower()
    if ext == "pdf":
        doc = PdfReader(io.BytesIO(raw))
        if doc.is_encrypted or len(doc.pages) > 100:
            raise ValueError("Use an unlocked PDF with up to 100 pages.")
        pages = ((i + 1, p.extract_text() or "") for i, p in enumerate(doc.pages))
    elif ext == "docx":
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            if sum(i.file_size for i in z.infolist()) > 25_000_000:
                raise ValueError("Document expands beyond 25 MB.")
        doc = docx.Document(io.BytesIO(raw))
        pages = [
            (
                None,
                "\n".join(
                    [p.text for p in doc.paragraphs]
                    + [
                        cell.text
                        for table in doc.tables
                        for row in table.rows
                        for cell in row.cells
                    ]
                ),
            )
        ]
    elif ext in ("html", "htm"):
        # Treat saved articles as plain text. No scripts, remote loads or linked pages.
        html = BeautifulSoup(raw, "html.parser")
        for tag in html.select(
            "script, style, noscript, nav, footer, header, form, iframe, svg, template, [hidden]"
        ):
            tag.decompose()
        body = html.find("article") or html.find("main") or html.body or html
        pages = [(None, body.get_text(" ", strip=True))]
    elif ext == "md":
        text = raw.decode("utf-8-sig")
        # Respect section boundaries, so adjacent topics are retrieved separately.
        sections = re.split(r"(?m)(?=^#{1,6}[ \t]+)", text)
        pages = [(None, section) for section in sections if section.strip()]
    elif ext == "txt":
        pages = [(None, raw.decode("utf-8-sig"))]
    else:
        raise ValueError("Choose PDF, DOCX, TXT, HTML or Markdown.")
    parts = []
    for page, text in pages:
        heading = re.match(r"^#{1,6}[ \t]+([^\n]+)\n", text) if ext == "md" else None
        section_title = name
        if heading and text[heading.end() :].strip():
            section_title += " · " + heading.group(1).strip()[:90]
            text = text[heading.end() :]
        for body in chunks(text):
            if len(parts) >= 350:
                raise ValueError("Document exceeds 350 passages. Split it into smaller files.")
            parts.append({"title": section_title, "text": body, "page": page, "kind": "Document"})
    if not parts:
        raise ValueError("No readable text. Scanned PDFs require OCR before upload.")
    return parts


def europe(q):
    r = fetch(
        "https://www.ebi.ac.uk/europepmc/webservices/rest/search",
        query=q,
        pageSize=5,
        resultType="core",
        format="json",
    )
    found = []
    for x in r.json().get("resultList", {}).get("result", []):
        abstract = BeautifulSoup(x.get("abstractText", ""), "html.parser").get_text(" ", strip=True)
        url = "https://europepmc.org/article/" + quote(x["source"]) + "/" + quote(x["id"])
        found += article(
            x.get("title", ""),
            url,
            abstract,
            "Europe PMC",
            x.get("pubYear", ""),
            x.get("authorString", ""),
        )
    return found

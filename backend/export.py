import csv
import re
from html import escape
from io import BytesIO, StringIO
from pathlib import Path

from docx import Document
from reportlab.lib.colors import HexColor
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

font = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
if font.exists():
    pdfmetrics.registerFont(TTFont("DejaVu", str(font)))


def render(title, data, fmt):
    refs = data["refs"]

    def label(r):
        parts = [r["title"], r.get("author"), r.get("year"), r.get("url")]
        if r.get("page"):
            parts.append("p. " + str(r["page"]))
        return " · ".join(x for x in parts if x)

    sections = [(1, title), (2, "Findings")]
    for f in data["findings"]:
        sections.append(
            (
                0,
                ("[Direct excerpt] " if f["check"] == "Excerpt" else "")
                + f["text"]
                + " "
                + "".join(f"[{n}]" for n in f["refs"])
                + (" (review citation)" if f["check"] in ("Review", "Possible conflict") else ""),
            )
        )
    if data.get("coverage"):
        sections.append((0, data["coverage"]))
    sections.extend([(2, "Evidence")])
    for n, r in enumerate(refs, 1):
        sections.extend([(0, f"[{n}] " + label(r)), (0, r["text"])])
    buf = BytesIO()
    if fmt == "md":
        return "\n\n".join(
            ("#" * i + " " if i else "") + text for i, text in sections
        ), "text/markdown"
    if fmt == "docx":
        doc = Document()
        for i, text in sections:
            if i:
                doc.add_heading(text, i)
            else:
                doc.add_paragraph(text)
        doc.save(buf)
        return (
            buf.getvalue(),
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )
    if fmt == "csv":
        output = StringIO()
        writer = csv.writer(output)
        fields = ["title", "author", "year", "kind", "url", "page", "text"]
        writer.writerow(fields)
        for r in refs:
            writer.writerow(
                [
                    ("'" + v if v.lstrip().startswith(("=", "@", "+", "-")) else v)
                    for v in [str(r.get(k) or "") for k in fields]
                ]
            )
        return output.getvalue(), "text/csv"
    if fmt == "bib":

        def safe(v):
            return (
                re.sub(r"[{}\\]", "", v).replace("&", "\\&").replace("%", "\\%").replace("_", "\\_")
            )

        entries = []
        for i, r in enumerate(refs, 1):
            fields = [
                f"  {k} = {{{safe(r[k])}}}" for k in ("title", "author", "year", "url") if r.get(k)
            ]
            entries.append("@misc{researchos" + str(i) + ",\n" + ",\n".join(fields) + "\n}")
        return "\n\n".join(entries), "application/x-bibtex"
    styles = getSampleStyleSheet()
    flow = []
    for i, text in sections:
        style = styles[["BodyText", "Heading1", "Heading2"][i]]
        if font.exists():
            style.fontName = "DejaVu"
        style.textColor = HexColor("#0a695b" if i else "#1c3032")
        flow.extend([Paragraph(escape(text), style), Spacer(1, 8)])
    SimpleDocTemplate(buf, title=title, author="ResearchOS").build(flow)
    return buf.getvalue(), "application/pdf"

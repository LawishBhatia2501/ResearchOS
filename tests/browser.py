"""Browser acceptance test. Run against a disposable ResearchOS database."""

import io
import os
import shutil
import uuid

from docx import Document
from playwright.sync_api import expect, sync_playwright
from pypdf import PdfReader
from reportlab.pdfgen import canvas


def pdf():
    stream = io.BytesIO()
    page = canvas.Canvas(stream)
    page.drawString(40, 760, "This report is about the Aurora campus. The library is on campus.")
    page.showPage()
    page.drawString(
        40, 760, "The Aurora campus library opens at 8 AM and closes at 6 PM on weekdays."
    )
    page.save()
    return stream.getvalue()


def run(browser):
    page = browser.new_page(viewport={"width": 1366, "height": 768})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.set_default_timeout(20000)
    page.goto(os.environ.get("ROS_TEST_ORIGIN", "http://127.0.0.1:8091"))

    def btn(name, loc=page):
        return loc.get_by_role("button", name=name, exact=True).first

    def click(name, loc=page):
        btn(name, loc).click()

    def tab(name):
        click(name, page.locator(".tabs"))

    def dialog():
        return page.locator("[role=dialog]")

    def checkwidth():
        assert page.evaluate("document.documentElement.scrollWidth<=window.innerWidth")

    expect(page.locator(".cardBody")).to_have_count(3)
    for w, h in ((320, 568), (390, 844), (768, 900), (920, 650), (1366, 768)):
        page.set_viewport_size({"width": w, "height": h})
        page.wait_for_timeout(320)
        print(w, page.evaluate("document.documentElement.scrollWidth-innerWidth"))
        checkwidth()
    click("Sign in")
    click("Create account", dialog())
    name = "test_" + uuid.uuid4().hex[:10]
    pw = uuid.uuid4().hex
    page.get_by_label("Username").fill(name)
    dialog().locator("input[type=password]").fill(pw)
    click("Create account", dialog())
    expect(page.locator("nav .profile")).to_contain_text(name)
    click("Create workspace")
    page.get_by_label("Workspace name").fill("Campus research")
    click("Create workspace", dialog())
    page.get_by_role("heading", name="Campus research").wait_for()
    click("New research", page.locator("main"))
    click("Attach files")
    page.locator("input[type=file]").set_input_files(
        [
            {"name": "schedule.pdf", "mimeType": "application/pdf", "buffer": pdf()},
            {
                "name": "weekends.txt",
                "mimeType": "text/plain",
                "buffer": b"The Aurora campus library is closed on Saturdays and Sundays. Books can be returned via the outdoor box.",
            },
        ]
    )
    dialog().get_by_text("weekends.txt", exact=True).wait_for(timeout=40000)
    click("Done")
    expect(page.locator(".chips button")).to_have_count(2)
    page.get_by_label("Research question").fill(
        "What are the opening hours of the Aurora campus library on weekdays and weekends?"
    )
    click("Start research")
    page.locator(".progress").wait_for()
    print("Started private PDF + TXT research", flush=True)
    page.reload()
    page.locator(".finding").first.wait_for(timeout=250000)
    print("Findings:", page.locator(".finding").all_inner_texts(), flush=True)
    assert (
        "Aurora" in page.locator("article").inner_text()
        or "library" in page.locator("article").inner_text()
    )
    assert (
        "Page 2" in page.locator("main").inner_text() or "p. 2" in page.locator("main").inner_text()
    )
    page.locator(".finding .cite").first.click()
    dialog().locator("blockquote").wait_for()
    click("Close", dialog())
    tab("Evidence")
    assert page.locator(".audit").count() > 0
    tab("Compare")
    assert page.locator("tbody tr").count() >= 2
    tab("Graph")
    page.locator(".graph g").last.click()
    click("Close", dialog())
    tab("Ask")
    page.get_by_role("textbox", name="Ask a follow-up").fill("Can I return books on Sundays?")
    click("Send question")
    page.locator(".chat").first.wait_for(timeout=180000)
    print("Follow-up:", page.locator(".chat").first.inner_text(), flush=True)
    assert page.locator(".chat .cite").count()
    expect(page.locator(".chat").first).to_contain_text("outdoor box")
    page.locator(".chat .cite").first.click()
    expect(dialog().locator("blockquote")).to_contain_text("outdoor box")
    click("Close", dialog())
    click("Bookmark report")
    expect(page.locator(".tools .icon").first.locator("svg")).to_have_attribute(
        "fill", "currentColor"
    )
    click("Export")
    for ext in ["md", "pdf", "docx", "bib", "csv"]:
        with page.expect_download() as wait:
            dialog().locator('a[href$="/' + ext + '"]').click()
        data = wait.value.path().read_bytes()
        assert len(data) > 45
        if ext == "pdf":
            assert "Aurora" in PdfReader(io.BytesIO(data)).pages[0].extract_text()
        if ext == "docx":
            assert "Aurora" in Document(io.BytesIO(data)).paragraphs[0].text
    click("Close", dialog())
    print("All five exports OK", flush=True)
    click("Share report")
    click("Create link")
    link = dialog().locator("input").input_value()
    reader = browser.new_page(viewport={"width": 360, "height": 800})
    reader.goto(link)
    reader.locator(".finding").first.wait_for()
    assert not reader.get_by_text("Ask", exact=True).count()
    assert reader.evaluate("document.documentElement.scrollWidth<=window.innerWidth")
    click("Revoke")
    btn("Create link").wait_for()
    reader.reload()
    reader.get_by_text("Not found.").first.wait_for()
    reader.close()
    click("Close", dialog())
    click("Settings")
    click("Sign out")
    btn("Sign in").wait_for()
    click("Sign in")
    page.get_by_label("Username").fill(name)
    dialog().locator("input[type=password]").fill(pw)
    click("Sign in", dialog())
    expect(page.locator("nav .profile")).to_contain_text(name)
    click("Bookmarks")
    page.locator(".rowLink").first.click()
    tab("Ask")
    expect(page.locator(".chat")).to_have_count(1)
    assert not errors, errors
    print(
        "PASS · guest, account, workspace, upload, reload, report, citations, chat, map, exports, share, revoke, sign-in",
        flush=True,
    )


if __name__ == "__main__":
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=shutil.which("chromium"))
        try:
            run(b)
        finally:
            b.close()

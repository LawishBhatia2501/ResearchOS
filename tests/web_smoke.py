"""Opt-in live web test with a public question, using an isolated guest session."""

import os
import shutil

from playwright.sync_api import expect, sync_playwright


def run(browser):
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(os.environ.get("ROS_TEST_ORIGIN", "http://127.0.0.1:8091"))
    page.locator(".cardBody").first.wait_for()
    page.get_by_label("Research question").fill("How does wind energy reduce carbon emissions?")
    start = page.get_by_role("button", name="Start research", exact=True).first
    start.click()
    page.get_by_text("Review your research plan").wait_for(timeout=150000)
    queries = page.locator(".planRow input").evaluate_all("nodes => nodes.map(n => n.value)")
    print("Planned queries", queries)
    assert queries and "wind" in queries[0].lower()
    start.click()
    page.locator(".progress").wait_for(timeout=15000)
    page.locator(".finding, .sheet .end .primary").first.wait_for(timeout=360000)
    print(page.locator("main").inner_text()[:2000])
    expect(page.locator(".finding").first).to_be_visible()
    assert "wind" in page.locator(".references").inner_text().lower()
    page.locator(".finding .cite").first.click()
    passage = page.locator(".passage")
    expect(passage.locator("blockquote")).to_be_visible()
    assert passage.locator("h3 a").first.get_attribute("href").startswith("https://")
    assert not errors, errors
    print("PASS · public sources, plan approval, report, evidence and links")


if __name__ == "__main__":
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=shutil.which("chromium"))
        try:
            run(browser)
        finally:
            browser.close()

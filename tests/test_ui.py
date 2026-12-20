"""Optional UI smoke test. Uses the real desktop adapter with a local paper fixture."""

import json
import os

import pytest

from miner import app


@pytest.mark.skipif(
    os.getenv("LTM_TEST_UI") != "1", reason="Requires Playwright and Chrome"
)
def test_picker_and_library(tmp_path, monkeypatch):
    from playwright.sync_api import sync_playwright

    from miner.pdf import fitz

    path = tmp_path / "app_config.json"
    path.write_text(json.dumps({"storage_path": str(tmp_path)}))
    desktop = app.Desktop(path)
    paper = r"""\begin{table}\caption{First}\begin{tabular}{lr}Model&Score\\A&1\\\end{tabular}\end{table}
    \begin{table*}\caption{Second}\begin{tabular}{lr}Model&Score\\B&2\\\end{tabular}\end{table*}"""
    monkeypatch.setattr(
        app,
        "download",
        lambda _, part, *args: paper.encode() if part == "e-print" else b"",
    )
    monkeypatch.setattr("miner.render.engine", lambda: str(tmp_path / "missing-engine"))
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page(
            viewport={"width": 880, "height": 600}, reduced_motion="reduce"
        )
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.set_default_timeout(5000)
        page.expose_function(
            "call_app", lambda name, *args: getattr(desktop, name)(*args)
        )
        page.set_content(app.page())
        page.evaluate("""() => {
          window.pywebview = {api:new Proxy({}, {get: (_,name) => (...args) => window.call_app(name,...args)})};
          window.dispatchEvent(new Event('pywebviewready'));
        }""")
        page.wait_for_selector(".empty")
        page.fill("#paper", "https://arxiv.org/abs/1706.03762")
        page.click("#preview")
        page.wait_for_selector(".card canvas")
        assert page.locator(".card").count() == 2
        assert page.is_disabled("#extract")
        page.click("#all")
        assert page.locator(".card input:checked").count() == 2
        page.click("#invert")
        assert page.is_disabled("#extract")
        page.keyboard.press("Escape")
        assert desktop.search()["total"] == 0
        page.click("#preview")
        page.locator(".card").nth(1).click()
        page.click("#extract")
        page.wait_for_selector("#missing:visible")
        assert desktop.search()["total"] == 1 and page.inner_text("#title") == "Second"
        page.click("[data-tab=original]")
        assert "B&2" in page.inner_text("#code")
        page.click("[data-tab=note]")
        page.fill("#note", "中文笔记")
        page.click("#save")
        page.wait_for_selector(".entry small:text('中文笔记')")
        page.click("#lang")
        page.wait_for_selector("#new span:text('New extraction')")
        assert page.locator("#new span").bounding_box()["height"] < 28
        page.click("#trash")
        page.click("#remove")
        page.wait_for_selector(".empty")
        assert not errors and not desktop.search()["total"]
        # Missing engine, but a matching PDF must stay visibly distinct from a render.
        with fitz.open() as pdf:
            sheet = pdf.new_page()
            sheet.insert_text(
                (72, 70), "Model              Score\nBaseline              99"
            )
            sheet.insert_text((72, 105), "Table 1 Example results.")
            data = pdf.tobytes()
        sample = r"\begin{table}\caption{Example results}\begin{tabular}{lr}Model&Score\\Baseline&99\\\end{tabular}\end{table}"
        monkeypatch.setattr(
            app,
            "download",
            lambda _, part, *args: sample.encode() if part == "e-print" else data,
        )
        page.fill("#paper", "2401.11223")
        page.click("#preview")
        page.wait_for_selector(".thumb img")
        page.click("#extract")
        page.wait_for_selector("#image:visible")
        assert "Original PDF crop" in page.inner_text("#byline")
        opened = []
        monkeypatch.setattr(app.webbrowser, "open", opened.append)
        page.click("#originalPage")
        page.wait_for_timeout(100)
        assert opened == ["https://arxiv.org/pdf/2401.11223#page=1"]
        page.click("#zoom")
        assert page.inner_text("#viewer p") == "Example results"
        page.click("#viewer img")
        assert page.locator("#viewer img.actual").count() == 1
        page.keyboard.press("Escape")
        page.click("#diagnostic summary")
        assert "Tectonic not found" in page.inner_text("#diagnostic pre")
        page.click("#new")
        page.fill("#paper", "2401.11223")
        page.click("#mask + b")
        page.click("#preview")
        page.click("#extract")
        page.wait_for_selector("#missing:visible")
        assert "1 cell masked" in page.inner_text("#byline")
        page.click("[data-tab=original]")
        assert "99" not in page.inner_text("#code")
        assert not errors
        browser.close()

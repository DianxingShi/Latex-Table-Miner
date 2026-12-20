"""Library previews are read-only and keep table IDs across paging and filtering."""

import base64
import io
import json
import os

import pytest
from PIL import Image

from miner.app import Desktop, page
from miner.latex import Document
from miner.render import Result
from miner.tables import Table

GRID = r"\begin{tabular}{lr}Key & Value\\ Masked & -\\\end{tabular}"


@pytest.fixture
def desktop(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"storage_path": str(tmp_path)}))
    return Desktop(path)


def add(desktop, ordinal, image=None, paper="2101.11223"):
    table = Table("table", f"Caption {ordinal}", "", GRID, GRID)
    result = Result(Document(GRID, ()), GRID, image, "local" if image else "source")
    return desktop._lib.add(paper, ordinal, table, result, created_at="2025-10-20")


def png(width, height):
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), "white").save(buffer, "PNG")
    return buffer.getvalue()


def test_gallery_images_are_bounded_and_use_saved_files(desktop, monkeypatch):
    data = png(1600, 900)
    first = add(desktop, 2, data)
    second = add(desktop, 1)
    desktop.note(first, "Personal note")

    def unexpected(*args):
        pytest.fail("Gallery must not load inspector details or re-render")

    monkeypatch.setattr(desktop._lib, "detail", unexpected)
    monkeypatch.setattr("miner.app.render", unexpected)
    items = desktop.gallery_images([second, first])
    assert set(items[first]) == {"image"}
    with Image.open(io.BytesIO(base64.b64decode(items[first]["image"]))) as image:
        assert image.width <= 820 and image.height <= 520
    assert (
        base64.b64decode(desktop.gallery_images([first], True)[first]["image"]) == data
    )
    assert items[second]["rows"] == [["Key", "Value"], ["Masked", "-"]]
    assert desktop.gallery_images([second], True) == {}
    assert desktop.gallery_images([first, second]) == items
    with pytest.raises(ValueError):
        desktop.gallery_images([first] * 9)
    with pytest.raises(ValueError):
        desktop.gallery_images([first, second], True)
    with pytest.raises(ValueError):
        desktop.gallery_images(["1"])
    desktop.delete(first)
    assert desktop.gallery_images([first]) == {}
    assert desktop.search()["total"] == 1


def test_corrupt_image_does_not_break_neighbors(desktop):
    first = add(desktop, 1, b"not a png")
    second = add(desktop, 2, png(55, 55))
    third = add(desktop, 3, png(5, 50))
    with desktop._lib.connect() as conn:
        name = conn.execute(
            "SELECT image_filename FROM tables WHERE id=?", (third,)
        ).fetchone()[0]
    (desktop._lib.images / name).unlink()
    data = desktop.gallery_images([first, second, third])
    assert data[first]["rows"] == data[third]["rows"]
    assert data[second]["image"]


@pytest.mark.skipif(
    os.getenv("LTM_TEST_UI") != "1", reason="Requires Playwright and Chrome"
)
def test_gallery_scroll_hover_filter_and_navigation(desktop):
    from playwright.sync_api import sync_playwright

    image = png(980, 620)
    for i in range(1, 56):
        add(desktop, i, image)
    last = add(desktop, 56, image, "2202.22334")
    calls = []
    errors = []

    def dispatch(name, *args):
        calls.append(name)
        return getattr(desktop, name)(*args)

    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True)
        tab = browser.new_page(
            viewport={"width": 1240, "height": 836}, reduced_motion="no-preference"
        )
        tab.set_default_timeout(5000)
        tab.on("pageerror", lambda err: errors.append(str(err)))
        tab.expose_function("call_app", dispatch)
        tab.set_content(page())
        tab.evaluate("""() => {
          window.pywebview={api:new Proxy({}, {get: (_,key)=>(...args)=>window.call_app(key,...args)})};
          window.dispatchEvent(new Event('pywebviewready'));
        }""")
        tab.click("#galleryButton")
        tab.wait_for_selector(".gallery-tile img")
        assert tab.locator(".gallery-tile").count() == 50
        assert tab.locator(".gallery-media img").count() < 50
        assert "Caption" not in tab.inner_text("#gallery")
        first = tab.locator(".gallery-tile").first
        original_width = first.bounding_box()["width"]
        neighbor = tab.locator(".gallery-tile").nth(1).bounding_box()
        first.hover()
        tab.wait_for_selector(".zoomed .original")
        tab.wait_for_function(
            "document.querySelector('.zoomed .gallery-face')?.offsetWidth > "
            + str(original_width * 1.5)
        )
        assert tab.locator(".gallery-tile").nth(1).bounding_box() == neighbor
        assert tab.eval_on_selector(
            ".zoomed .gallery-face",
            "e=>getComputedStyle(e).transitionTimingFunction.includes('linear')",
        )
        assert "detail" not in calls
        tab.mouse.wheel(0, 420)
        tab.wait_for_function(
            "document.getElementById('galleryScroll').scrollTop >= 419"
        )
        assert tab.locator(".zoomed").count() == 0
        tab.mouse.wheel(0, -200)
        tab.wait_for_function(
            "document.getElementById('galleryScroll').scrollTop <= 221"
        )
        tab.eval_on_selector("#galleryScroll", "e=>e.scrollTop=e.scrollHeight")
        tab.wait_for_function("document.querySelectorAll('.gallery-tile').length===56")
        tab.eval_on_selector("#galleryScroll", "e=>e.scrollTop=e.scrollHeight")
        tab.wait_for_selector(".gallery-tile:last-child img")
        tab.locator(".gallery-tile").last.hover()
        tab.wait_for_selector(".zoomed .original")
        tab.wait_for_timeout(240)
        rect = tab.locator(".zoomed .gallery-face").bounding_box()
        assert rect["x"] >= 0 and rect["x"] + rect["width"] <= 1240
        assert rect["y"] >= 0 and rect["y"] + rect["height"] <= 836
        y = tab.eval_on_selector("#galleryScroll", "e=>e.scrollTop")
        tab.locator(".zoomed .gallery-face").click()
        tab.wait_for_selector("#detail:visible")
        assert tab.locator(".entry.active").get_attribute("data-id") == str(last)
        assert tab.inner_text("#title") == "Caption 56"
        assert calls.count("detail") == 1
        tab.click("#galleryButton")
        tab.wait_for_function(
            "document.getElementById('galleryScroll').scrollTop >= " + str(y - 2)
        )
        tab.keyboard.press("Escape")
        tab.wait_for_selector("#detail:visible")
        tab.fill("#query", "2202.22334")
        tab.wait_for_function("document.querySelectorAll('.entry').length===1")
        tab.click("#galleryButton")
        tab.wait_for_selector(".gallery-tile img")
        assert tab.locator(".gallery-tile").count() == 1
        assert tab.locator(".gallery-tile").get_attribute("data-id") == str(last)
        tab.click("#exitGallery")
        tab.wait_for_selector("#detail:visible")
        assert not errors
        browser.close()

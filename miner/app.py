"""Desktop adapter. The WebView calls these methods on background threads."""

from __future__ import annotations

import sys
import time
import uuid
import webbrowser
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from threading import Event, Lock

from .latex import Preamble
from .library import Library, load_config, persist
from .pdf import scan_pdf
from .render import render
from .repair import repair
from .source import assemble, download, local_source, normalize_arxiv, unpack
from .tables import discover

ROOT = Path(__file__).resolve().parents[1]


def page() -> str:
    folder = ROOT / "ui"
    html = (folder / "index.html").read_text(encoding="utf-8")
    return (
        html.replace("/* styles */", (folder / "style.css").read_text(encoding="utf-8"))
        .replace("/* gallery */", (folder / "gallery.js").read_text(encoding="utf-8"))
        .replace("/* client */", (folder / "app.js").read_text(encoding="utf-8"))
    )


class Desktop:
    def __init__(self, config_path: Path | None = None):
        self._path = config_path or Path.home() / ".ltminer" / "app_config.json"
        config = self._path
        if not config.is_file() and not config_path:
            home = (
                Path(sys.executable).parent if getattr(sys, "frozen", False) else ROOT
            )
            for path in (home / "app_config.json", Path.cwd() / "app_config.json"):
                if path.is_file():
                    config = path
                    break
        self._config = load_config(config)
        self._lib = Library(self._config["storage_path"])
        self._window = None
        self._lock = Lock()
        self._stop = Event()
        self._previews_stop = Event()
        self._progress = {}
        self._folder = self._config["storage_path"]
        self._token = None
        self._cache = None
        self._config["ai"] = False

    @contextmanager
    def _task(self, *, keep_previews=False):
        if not self._lock.acquire(False):
            raise ValueError("Another task is running")
        try:
            self._stop.clear()
            if not keep_previews:
                self._previews_stop.set()
            self._progress = {}
            yield
        finally:
            self._lock.release()

    def settings(self):
        public = {k: v for k, v in self._config.items() if k != "api_key"}
        public["has_key"] = bool(self._config.get("api_key"))
        return public

    def folder(self):
        import webview

        selected = self._window.create_file_dialog(webview.FileDialog.FOLDER)
        if selected:
            self._folder = selected[0]
            return self._folder

    def configure(self, values):
        with self._task():
            config = self._config.copy()
            for name in (
                "base_url",
                "provider",
                "model",
                "language",
                "clean_char",
                "ai",
            ):
                if name in values:
                    config[name] = values[name]
            if values.get("storage_path") == self._folder:
                config["storage_path"] = self._folder
            if any(config[k] != self._config[k] for k in ("base_url", "provider")):
                config.pop("api_key", None)
            if values.get("api_key"):
                config["api_key"] = values["api_key"]
            if config["ai"] and not (
                config.get("api_key")
                and config["model"]
                and (
                    config["provider"] == "Google"
                    or config["base_url"].startswith(
                        ("https://", "http://localhost", "http://127.0.0.1")
                    )
                )
            ):
                raise ValueError(
                    "AI repair requires an API key, model and provider URL"
                )
            lib = (
                Library(config["storage_path"])
                if config["storage_path"] != self._config["storage_path"]
                else self._lib
            )
            persist(self._path, config)
            self._config = config
            self._lib = lib
            return self.settings()

    def author(self):
        webbrowser.open("https://github.com/DianxingShi")

    def open_paper(self, tid):
        row = self._lib.detail(tid)
        paper = normalize_arxiv(row["arxiv_id"])
        page = row["pdf_page"]
        fragment = f"#page={page}" if isinstance(page, int) and page > 0 else ""
        webbrowser.open(f"https://arxiv.org/pdf/{paper}{fragment}")

    def progress(self):
        return self._progress

    def cancel(self):
        self._stop.set()
        self._previews_stop.set()

    def scan(self, value):
        with self._task():
            if value is None:
                import webview

                chosen = self._window.create_file_dialog(
                    webview.FileDialog.OPEN, file_types=("LaTeX (*.tex;*.ltx)",)
                )
                if not chosen:
                    return None
                path = Path(chosen[0])
                source = local_source(path)
                return self._prepare(path.name, source, path.with_suffix(".pdf"))

            paper = normalize_arxiv(value)
            if (
                self._cache
                and self._cache[0] == paper
                and time.monotonic() - self._cache[1] < 600
            ):
                _, _, source, preview = self._cache
            else:
                data = download(paper, "e-print", self._stop.is_set)
                source = assemble(unpack(data))
                preview = None
                self._cache = paper, time.monotonic(), source, None
            return self._prepare(paper, source, None, preview)

    def _prepare(self, paper, source, pdf, preview=None):
        self._token = uuid.uuid4().hex
        self._paper = paper
        self._pdf = pdf
        self._source = source
        self._tables = discover(source)
        self._cards = [table.card(i) for i, table in enumerate(self._tables)]
        self._previews_stop = Event()
        self._preview_ready = None
        self._preview = preview
        return {
            "token": self._token,
            "paper": paper,
            "cards": self._cards,
            "shots": preview.shots if preview else None,
        }

    def previews(self, token):
        # The optional PDF never holds the job lock or triggers an extra download.
        stop = self._previews_stop
        paper, pdf, cards = self._paper, self._pdf, self._cards
        if token != self._token or stop.is_set():
            return {}
        ready = self._preview_ready = Event()
        read_citations = r"\citenum" in self._source
        try:
            if pdf:
                if not pdf.is_file() or pdf.stat().st_size > 64 * 1024**2:
                    return {}
                data = pdf.read_bytes()
            else:
                data = download(paper, "pdf", stop.is_set)
            if stop.is_set():
                return {}
            preview = scan_pdf(data, cards, stop.is_set, read_citations=read_citations)
            if token == self._token and not stop.is_set():
                self._preview = preview
                if not pdf and self._cache:
                    self._cache = (*self._cache[:3], preview if preview.shots else None)
            return preview.shots
        except (OSError, RuntimeError, ValueError):
            # A project need not ship a PDF. Every card already has TeX rows.
            return {}
        finally:
            ready.set()

    def extract(self, token, indices, mask=False):
        with self._task(keep_previews=True):
            if not token or token != self._token:
                raise ValueError("Please scan the paper again")
            if not indices or any(
                type(i) is not int or i < 0 or i >= len(self._tables) for i in indices
            ):
                raise ValueError("Invalid table selection")
            selected = sorted(set(indices))
            replacement = (
                (" " if self._config["clean_char"] == "SPACE" else "-")
                if mask
                else None
            )
            created_at = datetime.now().isoformat()

            def assist(tex, error):
                if self._stop.is_set():
                    return ""
                return repair(self._config, tex, error)

            preamble = Preamble(self._source)
            # If the user selected a citation-heavy table before the PDF arrived,
            # give the in-flight crop a short chance to recover its reference numbers.
            ready = self._preview_ready
            if ready and not ready.is_set() and r"\citenum" in self._source:
                for index in selected:
                    body = self._tables[index].body
                    if r"\citenum" in body or any(
                        r"\citenum" in dep for dep in preamble.dependencies(body)
                    ):
                        ready.wait(timeout=1.5)
                        break
            if self._preview:
                preamble.citation_numbers = self._preview.citations
            deadline = time.monotonic() + 1.5
            saved = {}
            rendered = pdf_previews = 0

            def work(index):
                if not self._stop.is_set():
                    return render(
                        self._tables[index],
                        preamble,
                        replacement,
                        assist if self._config["ai"] else None,
                    )

            self._progress = {"done": 0, "total": len(selected)}
            with ThreadPoolExecutor(max_workers=2) as pool:
                jobs = {pool.submit(work, index): index for index in selected}
                for job in as_completed(jobs):
                    index = jobs[job]
                    result = job.result()
                    if result is None or self._stop.is_set():
                        continue
                    if not result.image and not mask and ready and not ready.is_set():
                        ready.wait(timeout=max(0, deadline - time.monotonic()))
                    result = result.with_pdf_fallback(self._preview, index, masked=mask)
                    if self._stop.is_set():
                        break
                    saved[index] = self._lib.add(
                        self._paper,
                        index + 1,
                        self._tables[index],
                        result,
                        created_at,
                        pdf_page=self._preview.shots.get(index, {}).get("page")
                        if self._preview
                        else None,
                    )
                    if result.method == "pdf":
                        pdf_previews += 1
                    elif result.image:
                        rendered += 1
                    self._progress = {"done": len(saved), "total": len(selected)}
            self._previews_stop.set()
            return {
                "ids": [saved[i] for i in sorted(saved)],
                "rendered": rendered,
                "pdf_previews": pdf_previews,
                "cancelled": self._stop.is_set(),
            }

    def search(self, query="", offset=0):
        return self._lib.search(query, offset)

    def gallery_images(self, ids, large=False):
        return self._lib.gallery_images(ids, large)

    def detail(self, tid):
        row = self._lib.detail(tid)
        try:
            normalize_arxiv(row["arxiv_id"] or "")
            row["has_paper"] = True
        except ValueError:
            row["has_paper"] = False
        return row

    def note(self, tid, value):
        self._lib.note(tid, value)

    def delete(self, tid):
        self._lib.delete(tid)

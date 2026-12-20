"""Bounded, isolated Tectonic jobs. Compilation errors never discard the source."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path

from .latex import BLOCKED, Document, Preamble, document, grids_only
from .pdf import PaperPDF, render_pdf
from .tables import Table, mask_table


class CompileError(Exception):
    pass


class EngineError(Exception):
    pass


@dataclass(frozen=True)
class Result:
    doc: Document
    original: str
    image: bytes | None
    method: str
    error: str = ""
    masked_cells: int | None = None

    def with_pdf_fallback(self, pdf: PaperPDF | None, index: int, *, masked: bool):
        """Keep the compilation diagnostic. Never store original pixels in masked mode."""
        if masked or self.masked_cells is not None or self.image or not pdf:
            return self
        try:
            image = pdf.original_crop(index)
        except (ValueError, RuntimeError, OSError):
            return self
        return replace(self, image=image, method="pdf") if image else self


def engine() -> str:
    override = os.environ.get("LTM_TECTONIC")
    if override:
        return override
    folder = (
        Path(sys.executable).parent
        if getattr(sys, "frozen", False)
        else Path(__file__).resolve().parents[1]
    )
    binary = folder / ("tectonic.exe" if os.name == "nt" else "tectonic")
    if binary.is_file():
        return str(binary)
    bundled = Path(__file__).resolve().parents[1] / binary.name
    return str(bundled) if bundled.is_file() else shutil.which("tectonic") or "tectonic"


def _invoke(binary, folder, cached, reruns):
    args = [
        binary,
        "--untrusted",
        "--reruns",
        str(reruns),
        "--color",
        "never",
        "--keep-logs",
    ]
    if cached:
        args.append("--only-cached")
    try:
        with (folder / "engine.txt").open("wb") as output:
            result = subprocess.run(
                [*args, "table.tex"],
                check=False,
                cwd=folder,
                stdout=output,
                stderr=subprocess.STDOUT,
                timeout=18 if cached else 90,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
    except FileNotFoundError as exc:
        raise EngineError(
            "Tectonic not found. Place it next to LT Miner or on PATH."
        ) from exc
    except subprocess.TimeoutExpired as exc:
        raise EngineError(
            "Tectonic timed out. Check your TeX bundle and network."
        ) from exc
    if result.returncode == 0 and (folder / "table.pdf").exists():
        return ""
    with (folder / "engine.txt").open("rb") as f:
        f.seek(max(0, f.seek(0, 2) - 5000))
        output = f.read().decode("utf-8", "replace")
    errors = [s for s in output.splitlines() if "error:" in s and "Fontconfig" not in s]
    message = "\n".join(errors) or output or "No PDF generated"
    log_path = folder / "table.log"
    if log_path.is_file():
        log = log_path.read_bytes()[-6000:].decode("utf-8", "replace")
        detail = re.search(r"^! .+(?:\n.*){0,4}", log, re.MULTILINE)
        if detail:
            message += "\n" + detail[0]
    return message[:1200]


@lru_cache(maxsize=24)
def compile_tex(tex: str, binary: str) -> bytes:
    if len(tex) > 512_000:
        raise EngineError("Table too large to preview")
    with tempfile.TemporaryDirectory(prefix="ltminer-") as tmp:
        folder = Path(tmp)
        (folder / "table.tex").write_text(tex, encoding="utf-8")
        # nicematrix positions blocks and backgrounds from the auxiliary file.
        reruns = int(r"\usepackage{nicematrix}" in tex)
        error = _invoke(binary, folder, True, reruns)
        if error and re.search(
            r"not found|not load|could not be found|not cached|bundle|network|font metric|\.fmt\b|"
            r"Failed to open|unable to find|can't find file|physical.+font|\.vf\b",
            error,
            re.IGNORECASE,
        ):
            error = _invoke(binary, folder, False, reruns)
        if error:
            if re.search(
                r"bundle|connect|network|download|https?://|article\.cls",
                error,
                re.IGNORECASE,
            ):
                raise EngineError(error)
            raise CompileError(error)
        pdf = folder / "table.pdf"
        if pdf.stat().st_size > 32 * 1024**2:
            raise EngineError("PDF too large to preview")
        return render_pdf(pdf)


def render(table: Table, preamble: Preamble, replacement=None, repair=None) -> Result:
    if replacement is None:
        return _render_body(table.body, table.original, preamble, repair)
    body, changed = mask_table(table.body, replacement)
    return replace(_render_body(body, body, preamble, repair), masked_cells=changed)


def _render_body(body, original, preamble, repair) -> Result:
    doc = document(body, preamble)
    binary = engine()
    method = "local"
    error = ""
    try:
        if BLOCKED.search(body):
            # Some floats contain an unrelated figure next to the table.
            trimmed = grids_only(body)
            if not trimmed or BLOCKED.search(trimmed):
                raise EngineError(
                    "External files or unsupported TeX commands. Source saved without rendering."
                )
            body = trimmed
            method = "grid"
            doc = document(body, preamble)
        try:
            return Result(doc, original, compile_tex(doc.tex, binary), method)
        except CompileError as exc:
            error = str(exc)
        trimmed = grids_only(body)
        if trimmed and trimmed != body:
            retry = document(trimmed, preamble)
            try:
                return Result(retry, original, compile_tex(retry.tex, binary), "grid")
            except CompileError:
                pass
        if repair:
            # Only supplemental macro definitions are accepted. Never change the cells.
            extra = repair(doc.tex, error)
            if extra:
                fixed = document(body, preamble, extra)
                return Result(fixed, original, compile_tex(fixed.tex, binary), "ai")
    except (CompileError, EngineError, OSError, ValueError, RuntimeError) as exc:
        error = str(exc)
    return Result(doc, original, None, "source", error[:1200])

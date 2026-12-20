"""Read projects as text. Never extract an arXiv archive onto the filesystem."""

from __future__ import annotations

import gzip
import io
import posixpath
import re
import tarfile
from pathlib import Path
from urllib.parse import urlsplit

import requests

MAX_DOWNLOAD = 64 * 1024**2
MAX_TEXT = 16 * 1024**2
MAX_FILES = 2048
MAX_EXPANDED = 256 * 1024**2
ID = re.compile(
    r"(?:\d{2}(?:0[1-9]|1[0-2])\.\d{4,5}|[a-z][a-z0-9.-]*/\d{7})(?:v[1-9]\d*)?",
    re.IGNORECASE,
)
TEX_FILES = (".tex", ".ltx", ".sty")
INCLUDE = re.compile(
    r"\\(?:input|include|subfile)\b\s*(?:\{([^{}]+)\}|([^\s{}%\\]+))"
    r"|\\(?:usepackage|RequirePackage)(?:\s*\[[^]]*\])?\s*\{([^{}]+)\}"
)
IGNORED = re.compile(
    r"\\begin\s*\{(verbatim\*?|Verbatim|lstlisting|minted|comment|filecontents\*?)\}.*?\\end\s*\{\1\}"
    r"|\\verb\*?([^\s\w]).*?\2|\\iffalse\b.*?\\fi\b|\\[%\\]|%[^\n]*",
    re.DOTALL,
)


def normalize_arxiv(value: str) -> str:
    value = re.sub(r"^arxiv\s*:\s*", "", value.strip(), flags=re.IGNORECASE)
    if re.match(r"^(?:(?:www|export)\.)?arxiv\.org/", value, re.IGNORECASE):
        value = "https://" + value
    if "://" in value:
        parsed = urlsplit(value)
        if parsed.scheme not in ("http", "https") or parsed.netloc.lower() not in (
            "arxiv.org",
            "www.arxiv.org",
            "export.arxiv.org",
        ):
            raise ValueError("Expected an arXiv ID or arxiv.org/abs/ URL")
        path = re.fullmatch(r"/(?:abs|pdf)/(.+?)/?", parsed.path)
        value = path[1].removesuffix(".pdf") if path else ""
    if not ID.fullmatch(value):
        raise ValueError(
            "Invalid arXiv ID. Example: 1706.03762 or https://arxiv.org/abs/1706.03762v7"
        )
    return value


def download(identifier: str, part: str, cancelled=lambda: False) -> bytes:
    assert part in {"e-print", "pdf"}
    url = f"https://arxiv.org/{part}/{normalize_arxiv(identifier)}"
    with requests.get(
        url,
        stream=True,
        timeout=(6, 24),
        headers={"User-Agent": "Latex-Table-Miner/2.0"},
    ) as res:
        res.raise_for_status()
        data = bytearray()
        for chunk in res.iter_content(128 * 1024):
            if cancelled():
                raise InterruptedError
            data.extend(chunk)
            if len(data) > MAX_DOWNLOAD:
                raise ValueError("arXiv download exceeds 64 MiB")
        return bytes(data)


def clean(text: str) -> str:
    # Keep escaped percent signs and double backslashes. Preserve line numbers.
    return IGNORED.sub(
        lambda m: m[0] if m[0] in (r"\%", r"\\") else "\n" * m[0].count("\n"), text
    )


def decode(data: bytes) -> str:
    if b"\x00" in data or data.startswith((b"%PDF-", b"<!DOCTYPE", b"<html")):
        raise ValueError("No LaTeX source available")
    for codec in ("utf-8-sig", "gb18030", "latin1"):
        try:
            return clean(data.decode(codec))
        except UnicodeDecodeError:
            continue
    raise ValueError("Cannot decode TeX file")


def safe_name(name: str) -> str | None:
    name = posixpath.normpath(name.replace("\\", "/").strip())
    if name.startswith(("/", "../")) or name in (".", "..") or ":" in name:
        return None
    return name


def unpack(data: bytes) -> dict[str, str]:
    if len(data) > MAX_DOWNLOAD:
        raise ValueError("Source archive too large")
    stream = io.BytesIO(data)
    try:
        archive = tarfile.open(fileobj=stream, mode="r:*")  # noqa: SIM115 - closed below after format detection
    except tarfile.ReadError:
        if data.startswith(b"\x1f\x8b"):
            with gzip.GzipFile(fileobj=io.BytesIO(data)) as gz:
                data = gz.read(MAX_TEXT + 1)
        if len(data) > MAX_TEXT:
            raise ValueError("TeX file too large")
        return {"main.tex": decode(data)}

    files = {}
    total = 0
    with archive:
        for number, item in enumerate(archive):
            if number > 20000 or item.offset_data + item.size > MAX_EXPANDED:
                raise ValueError("Source archive too large")
            name = safe_name(item.name)
            if not item.isfile() or not name or not name.lower().endswith(TEX_FILES):
                continue
            total += item.size
            if total > MAX_TEXT or len(files) >= MAX_FILES:
                raise ValueError("Too much LaTeX source")
            with archive.extractfile(item) as part:
                files[name] = decode(part.read())
    if not files:
        raise ValueError("The archive contains no TeX files")
    return files


def assemble(
    files: dict[str, str], main: str | None = None, folder: Path | None = None
) -> str:
    """Expand reachable inputs in reading order, ignoring unused drafts and cycles."""
    if main:
        roots = [main]
    else:
        tex = [name for name in files if name.lower().endswith((".tex", ".ltx"))]
        roots = [name for name in tex if re.search(r"\\documentclass\b", files[name])]
        roots = sorted(
            roots or tex, key=lambda n: (posixpath.basename(n).lower() != "main.tex", n)
        )
    used = set()
    size = 0

    def lookup(parent: str, target: str, ext: str) -> str | None:
        nonlocal size
        if not target.endswith(TEX_FILES):
            target += ext
        for base in (posixpath.dirname(parent), ""):
            name = safe_name(posixpath.join(base, target))
            if not name:
                continue
            if folder and name not in files:
                file = (folder / name).resolve()
                if file.is_relative_to(folder) and file.is_file():
                    size += file.stat().st_size
                    if size > MAX_TEXT or len(files) >= MAX_FILES:
                        raise ValueError("Too much LaTeX source")
                    files[name] = decode(file.read_bytes())
            if name in files:
                return name
        return None

    def expand(name: str, depth: int = 0) -> str:
        if name in used or depth > 40:
            return ""
        used.add(name)

        def inline(match):
            if match[3]:
                # Read local package definitions as text, never load the style in TeX.
                styles = [
                    lookup(name, pkg.strip(), ".sty") for pkg in match[3].split(",")
                ]
                return (
                    match[0]
                    + "\n"
                    + "\n".join(expand(f, depth + 1) for f in styles if f)
                )
            target = lookup(name, (match[1] or match[2]).strip(), ".tex")
            return "\n" + expand(target, depth + 1) + "\n" if target else match[0]

        source = re.split(
            r"(?<=\\end\{document\})|\\endinput\b", files[name], maxsplit=1
        )[0]
        return INCLUDE.sub(inline, source)

    return "\n".join(expand(name) for name in roots)


def local_source(path: Path) -> str:
    path = path.resolve()
    if path.stat().st_size > MAX_TEXT:
        raise ValueError("TeX file too large")
    return assemble({path.name: decode(path.read_bytes())}, path.name, path.parent)

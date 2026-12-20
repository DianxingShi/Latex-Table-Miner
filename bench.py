"""Time discovery and optional rendering of local arXiv source archives.

Run python bench.py PATH [--render] with any directory containing NAME.tar.gz
and, optionally, NAME.pdf. Does not download papers or contact a model.
"""

import argparse
import statistics
import subprocess
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import perf_counter

from miner.latex import BLOCKED, Preamble, document
from miner.pdf import scan_pdf
from miner.render import engine, render
from miner.source import assemble, unpack
from miner.tables import discover


def compare_compilers(archive):
    """Compare just Tectonic on the same table with cached TeX resources."""
    source = assemble(unpack(archive.read_bytes()))
    body = discover(source)[0].body
    if BLOCKED.search(body):
        raise ValueError("Choose a table that does not reference external resources")
    # Fixed dependencies in revision 12bdf94. No AI calls or additional paper packages.
    old_packages = [
        "booktabs",
        "multirow",
        "multicol",
        "graphicx",
        "array",
        "makecell",
        "amsmath",
        "amssymb",
        "textcomp",
        "pifont",
        "adjustbox",
        "threeparttable",
        "tabularx",
        "longtable",
        "hhline",
        "colortbl",
        "soul",
        "ulem",
        "bm",
        "siunitx",
    ]
    old = "\n".join(
        [
            r"\documentclass[preview]{standalone}",
            r"\usepackage[table]{xcolor}",
            *(r"\usepackage{" + p + "}" for p in old_packages),
            r"\begin{document}",
            body,
            r"\end{document}",
        ]
    )
    new = document(body, Preamble(source)).tex
    timings = {"baseline": [], "current": []}
    with tempfile.TemporaryDirectory(prefix="ltminer-bench-") as tmp:
        for mode, tex in (("baseline", old), ("current", new)):
            (Path(tmp) / (mode + ".tex")).write_text(tex, encoding="utf-8")
        for iteration in range(8):
            for mode in reversed(timings) if iteration % 2 else timings:
                args = [engine(), "--untrusted"]
                if iteration:
                    args.append("--only-cached")
                if mode == "current":
                    args.extend(["--reruns", "0"])
                start = perf_counter()
                subprocess.run(
                    [*args, mode + ".tex"],
                    check=True,
                    cwd=tmp,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE,
                    timeout=90,
                )
                if iteration:
                    timings[mode].append(perf_counter() - start)
    for mode, times in timings.items():
        print(
            f"{mode} Tectonic median of {len(times)} runs: {statistics.median(times) * 1000:.0f} ms"
        )


def run(folder, compile_tables, mask=False):
    counts = Counter()
    package_counts = []
    durations = []
    for archive in sorted(folder.glob("*.tar.gz")):
        name = archive.name.removesuffix(".tar.gz")
        start = perf_counter()
        source = assemble(unpack(archive.read_bytes()))
        tables = discover(source)
        cards = [table.card(i) for i, table in enumerate(tables)]
        elapsed = (perf_counter() - start) * 1000
        pdf = folder / (name + ".pdf")
        preview = (
            scan_pdf(pdf.read_bytes(), cards, read_citations=r"\citenum" in source)
            if pdf.is_file()
            else None
        )
        shots = preview.shots if preview else {}
        print(
            f"{name}   scan {elapsed:6.1f} ms   candidates {len(tables):3}   PDF previews {len(shots):3}",
            flush=True,
        )
        counts.update(candidates=len(tables), thumbnails=len(shots))
        if compile_tables:
            start = perf_counter()
            preamble = Preamble(source, preview.citations if preview else None)

            def measure(table, preamble=preamble):
                before = perf_counter()
                result = render(table, preamble, "-" if mask else None)
                return result, perf_counter() - before

            with ThreadPoolExecutor(max_workers=2) as pool:
                for i, (result, duration) in enumerate(pool.map(measure, tables), 1):
                    result = result.with_pdf_fallback(preview, i - 1, masked=mask)
                    if mask:
                        counts["masked_cells"] += result.masked_cells
                        print(f"  Table {i}: {result.masked_cells} cells masked")
                    counts[result.method] += 1
                    package_counts.append(len(result.doc.packages))
                    durations.append(duration)
                    if result.error:
                        print(f"  {i} {result.error[:150]}")
            counts["render_seconds"] += perf_counter() - start
    print(dict(counts))
    if durations:
        print(
            f"Median per table {statistics.median(durations):.3f} s, mean packages {statistics.mean(package_counts):.2f}"
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--render", action="store_true")
    parser.add_argument(
        "--mask",
        action="store_true",
        help="Render with numeric masking and report the cell count per table",
    )
    parser.add_argument(
        "--compare",
        metavar="PAPER.tar.gz",
        help="Also time the first table in this archive",
    )
    args = parser.parse_args()
    run(args.folder, args.render or args.mask, args.mask)
    if args.compare:
        compare_compilers(args.folder / args.compare)

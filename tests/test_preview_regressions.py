"""Preview regressions using small independent fixtures, with no paper-specific rules."""

import json
import os
from unittest.mock import Mock

import pytest

from miner.app import Desktop
from miner.latex import Preamble, document, grids_only
from miner.pdf import _table_citations, fitz, scan_pdf
from miner.render import CompileError, render
from miner.tables import discover, mask_values, rows

REFERENCE = r"""
\newcommand{\origin}[1]{\textsuperscript{[\citenum{#1}]}}
\newcommand{\entry}[1]{Baseline\origin{#1}}
"""
GRID = r"\begin{tabular}{lr}Name & Value\\ \entry{some-key:2026} & 42\\\end{tabular}"
NICE = r"""
\begin{NiceTabular}{lc}
\CodeBefore\Body
Model & Score\\
Baseline & 93.5\\
\end{NiceTabular}
"""


def test_indirect_citation_numbers_are_scoped_and_not_invented():
    pre = Preamble(REFERENCE, {"some-key:2026": 23, "unrelated": 17})
    tex = document(GRID, pre).tex
    assert r"\providecommand{\citenum}" in tex and r"\bibcite{some-key:2026}{23}" in tex
    assert "unrelated" not in tex and "natbib" not in tex
    unrelated = document(GRID.replace(r"\entry{some-key:2026}", "Plain"), pre)
    assert r"\citenum" not in unrelated.tex
    offline = document(GRID, Preamble(REFERENCE))
    assert r"\bibcite" not in offline.tex and r"\citenum" in offline.tex
    own = document(GRID, Preamble(REFERENCE + r"\newcommand{\citenum}[1]{12}"))
    assert r"\providecommand{\citenum}" not in own.tex


def test_pdf_citation_reader_ignores_non_numeric_or_ambiguous_links():
    p = Mock()
    box = fitz.Rect(5, 5, 15, 15)
    p.get_links.return_value = [
        {"nameddest": target, "from": box}
        for target in [
            "cite.good",
            "cite.year",
            "cite.several",
            "subsection.1",
            "cite.range",
        ]
    ]
    p.get_textpage.return_value.extractTextbox.side_effect = [
        "X[7]",
        "2026",
        "[2][7]",
        "[2–5]",
    ]
    seen = {}
    _table_citations(p, box, seen)
    assert seen == {"good": {7}}


@pytest.mark.parametrize(
    "options",
    [
        r"\documentclass[11pt, dvipsnames]{someclass}",
        r"\PassOptionsToPackage{dvipsnames,unsupported}{xcolor}",
        r"\RequirePackage[dvipsnames]{xcolor}",
        r"\usepackage[ dvipsnames ]{xcolor,other}",
    ],
)
def test_color_options_forwarded_through_document_and_package(options):
    tex = document(r"\textcolor{ForestGreen}{Yes}", Preamble(options)).tex
    assert r"\usepackage[dvipsnames]{xcolor}" in tex
    assert "unsupported" not in tex and "someclass" not in tex


def test_mixed_grids_and_multiline_column_types():
    body = r"\badwrapper " + NICE + GRID
    retry = grids_only(body)
    assert "badwrapper" not in retry and NICE.strip() in retry and GRID in retry
    assert grids_only(body + r"\begin{tabular}{ll}") is None
    assert grids_only(body + r"\begin{CustomTabular}x\end{CustomTabular}") is None
    assert rows(NICE)[0] == ["Model", "Score"]
    assert "93.5" not in mask_values(NICE, "-")
    spec = r"\newcolumntype{L}{>{\raggedright\arraybackslash}p{2cm}}"
    doc = document(NICE.replace("{lc}", "\n{Lc}"), Preamble(spec))
    assert spec in doc.tex and "nicematrix" in doc.packages


def _pdf():
    with fitz.open() as pdf:
        page = pdf.new_page()
        page.insert_text((72, 70), "Name              Value\nBaseline             42")
        page.insert_text((72, 105), "Table 7 Example numeric results.")
        return pdf.tobytes()


def test_preview_fallback_is_explicit_cached_and_disabled_when_masked(
    tmp_path, monkeypatch
):
    path = tmp_path / "prefs.json"
    path.write_text(json.dumps({"storage_path": str(tmp_path)}))
    app = Desktop(path)
    paper = (
        r"\begin{table}\caption{Example numeric results}"
        + GRID.replace(r"\entry{some-key:2026}", "Baseline")
        + r"\end{table}"
    )
    requests = Mock(side_effect=[paper.encode(), _pdf()])
    monkeypatch.setattr("miner.app.download", requests)
    monkeypatch.setattr(
        "miner.render.compile_tex", Mock(side_effect=CompileError("invalid macro"))
    )
    batch = app.scan("2401.11223")
    assert app.previews(batch["token"])[0]["page"] == 1
    r = app.extract(batch["token"], [0])
    row = app.detail(r["ids"][0])
    assert r["rendered"] == 0 and r["pdf_previews"] == 1
    assert row["method"] == "pdf" and row["image"] and row["error"] == "invalid macro"
    again = app.scan("2401.11223")
    assert requests.call_count == 2 and again["shots"]
    masked = app.extract(again["token"], [0], True)
    masked_row = app.detail(masked["ids"][0])
    assert masked_row["method"] == "source" and not masked_row["image"]
    assert "42" not in masked_row["original"]


def test_wrong_caption_never_supplies_a_fallback():
    cards = [{"index": 0, "caption": "Unrelated subject", "rows": [["Baseline", "42"]]}]
    preview = scan_pdf(_pdf(), cards)
    assert not preview.shots and preview.original_crop(0) is None


@pytest.mark.skipif(os.getenv("LTM_TEST_TEX") != "1", reason="Requires Tectonic")
@pytest.mark.parametrize(
    ("body", "source"),
    [
        (NICE, ""),
        (GRID, REFERENCE),
        (
            GRID.replace(
                r"\entry{some-key:2026}",
                r"\hypersetup{citecolor=black}\citep*[see][p.~3]{a}",
            ),
            "",
        ),
        (
            GRID.replace(r"\entry{some-key:2026}", r"\textcolor{ForestGreen}{A}"),
            r"\documentclass[dvipsnames]{example}",
        ),
        (
            GRID.replace(
                r"\entry{some-key:2026}",
                r"\textcite{a} \citeauthor*{b} \citeyearpar{c}",
            ),
            "",
        ),
    ],
)
def test_standalone_regressions(body, source):
    r = render(discover(body)[0], Preamble(source))
    assert r.method == "local" and r.image, r.error

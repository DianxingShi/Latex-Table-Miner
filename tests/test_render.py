import os
from unittest.mock import Mock

import pytest

from miner import render as renderer
from miner.latex import Preamble, document
from miner.repair import repair
from miner.tables import discover

GRID = r"\begin{tabular}{lr}Name & Value\\Test & 4\\\end{tabular}"


def test_minimal_dependencies_and_transitive_definitions():
    preamble = Preamble(r"""
    \usepackage{unrelated,graphicx}
    \newcommand{\unused}{\textcolor{orange}{42}}
    \newcommand\valuecell[1]{\boldcell{{#1}}}
    \def\boldcell#1{\textbf{#1}\xspace}
    \renewcommand\cite{\citep}
    """)
    assert not document(GRID, preamble).packages
    doc = document(GRID.replace("4", r"\valuecell{4}\cite{x}\midrule"), preamble)
    assert set(doc.packages) == {"booktabs", "xspace"}
    assert r"\def\boldcell" in doc.tex and r"\newcommand\valuecell" in doc.tex
    assert r"\unused" not in doc.tex and r"\renewcommand\cite" not in doc.tex


def test_color_options_and_column_type():
    source = r"""\usepackage[dvipsnames]{xcolor}
    \definecolor{brand}{HTML}{FF6655}
    \newcolumntype{L}{>{\raggedright\arraybackslash}p{3cm}}"""
    doc = document(
        GRID.replace("lr", "Lr").replace("Test", r"\rowcolor{brand}Test"),
        Preamble(source),
    )
    assert r"\usepackage[dvipsnames,table]{xcolor}" in doc.tex
    assert r"\definecolor{brand}" in doc.tex and r"\newcolumntype{L}" in doc.tex


def test_compile_failure_retains_source_without_ai(monkeypatch):
    table = discover(GRID)[0]
    mock = Mock(side_effect=renderer.EngineError("offline"))
    monkeypatch.setattr(renderer, "compile_tex", mock)
    ai = Mock()
    result = renderer.render(table, Preamble(""), repair=ai)
    assert result.original == GRID and not result.image and result.error == "offline"
    ai.assert_not_called()


def test_local_retry_precedes_ai_and_stores_actual_tex(monkeypatch):
    table = discover(r"\begin{table}\missingwrapper " + GRID + r"\end{table}")[0]
    mock = Mock(side_effect=[renderer.CompileError("broken wrapper"), b"png"])
    monkeypatch.setattr(renderer, "compile_tex", mock)
    ai = Mock()
    result = renderer.render(table, Preamble(""), repair=ai)
    assert result.method == "grid" and result.doc.tex == mock.call_args.args[0]
    assert (
        "missingwrapper" not in result.doc.tex and "missingwrapper" in result.original
    )
    ai.assert_not_called()


def test_only_one_ai_call_and_no_unselected_source(monkeypatch):
    table = discover(GRID)[0]
    mock = Mock(side_effect=[renderer.CompileError("failed"), b"preview"])
    monkeypatch.setattr(renderer, "compile_tex", mock)
    ai = Mock(return_value=r"\providecommand{\test}{1}")
    result = renderer.render(table, Preamble("unrelated paper"), repair=ai)
    assert result.method == "ai"
    ai.assert_called_once()
    assert "unrelated paper" not in ai.call_args.args[0]
    assert GRID in result.doc.tex and result.doc.tex == mock.call_args.args[0]


def test_repair_accepts_only_scoped_definitions(monkeypatch):
    data = r"\providecommand{\custom}{A}\providecommand{\unrelated}{B}\begin{document}rewritten\end{document}"
    post = Mock()
    post.return_value.json.return_value = {"choices": [{"message": {"content": data}}]}
    monkeypatch.setattr("miner.repair.requests.post", post)
    result = repair(
        {
            "provider": "OpenAI",
            "api_key": "dummy",
            "model": "local",
            "base_url": "https://example.org",
        },
        r"\custom",
        "undefined",
    )
    assert result == r"\providecommand{\custom}{A}"
    post.assert_called_once()


def test_avoid_external_files_and_do_not_call_ai(monkeypatch):
    mock = Mock()
    monkeypatch.setattr(renderer, "compile_tex", mock)
    table = discover(GRID.replace("Test", r"\input{not-attached}"))[0]
    result = renderer.render(table, Preamble(""), repair=mock)
    assert not result.image
    mock.assert_not_called()


@pytest.mark.skipif(
    os.getenv("LTM_TEST_TEX") != "1", reason="Requires Tectonic and its bundle"
)
@pytest.mark.parametrize(
    "body", [GRID, GRID.replace("Test", "中文"), GRID.replace("tabular", "longtable")]
)
def test_tectonic(body):
    result = renderer.render(discover(body)[0], Preamble(""))
    assert result.image and result.image.startswith(b"\x89PNG"), result.error
    hits = renderer.compile_tex.cache_info().hits
    assert renderer.compile_tex(result.doc.tex, renderer.engine()) == result.image
    assert renderer.compile_tex.cache_info().hits == hits + 1

"""Measurement masking must not change identifiers, sparse cells or LaTeX structure."""

from unittest.mock import Mock

import pytest

from miner.latex import Preamble
from miner.render import render
from miner.tables import discover, mask_table
from miner.values import is_measurement


@pytest.mark.parametrize(
    "value",
    [
        "97m 45s",
        "164m 27s",
        "1h 2min 3.5s",
        r"45\,ms",
        r"3~min~20~s",
        "01:43:09",
        "0:54.5",
        "1小时20分钟",
        "8.2 GiB",
        "100K",
        "1,200.5",
        r"68\mathrm{m}\,23\mathrm{s}",
        r"\SI{2.3}{\milli\second}",
        r"99.1\%–99.3\%",
        r"$6.0\times10^{-4}$",
        r"10.6$\pm$0.2",
        r"90.4\textsubscript{$\pm$.7}",
        r"91.4 \scriptsize{$\pm$2.1}",
        "1.8 +/- 0.1",
        "3.14e+06",
        "2.5M",
        r"\$12K",
    ],
)
def test_whole_measurements(value):
    assert is_measurement(value)


@pytest.mark.parametrize(
    "value",
    [
        "Qwen2.5-7B-Base",
        "AZR-7B",
        r"\name{}-Coder-7B",
        "GSM8K",
        "ResNet-50",
        "MMLU-Pro",
        "SST-2",
        "F1",
        "v2",
        r"$O(n^2)$",
        r"\cite{2020}",
        "10-shot",
        "",
        "-",
        r"\ref{12}",
        r"\model{13}",
        "April 2024",
        "L2",
    ],
)
def test_keep_labels_formulas_and_unknown_macros(value):
    assert not is_measurement(value)


@pytest.mark.parametrize("replacement", ["-", " "])
def test_two_sections_keep_names_and_replace_entire_durations(replacement):
    table = r"""\begin{tabular}{llrr}
    \toprule Metric & Model & \textbf{GSM8K} & 2025 \\
    \midrule Length & Model2.5-7B & 394.2 & \textbf{3173} \\
    & \name{}-7B & 191.73 & 303.4 \\
    \midrule Time & Model2.5-7B & 97m 45s & \textbf{68m 23s} \\
    \cline{2-4} & \name{}-7B & 143m 2s & \underline{7m 44s} \\
    \bottomrule
    \end{tabular}"""
    masked, count = mask_table(table, replacement)
    assert count == 8
    for value in (
        "394.2",
        "3173",
        "191.73",
        "303.4",
        "97m",
        "45s",
        "68m",
        "23s",
        "143m",
        "2s",
        "7m",
        "44s",
    ):
        assert value not in masked
    assert masked.count("Model2.5-7B") == 2 and masked.count(r"\name{}-7B") == 2
    assert r"\textbf{GSM8K} & 2025" in masked and r"\cline{2-4}" in masked
    assert masked.count(r"\textbf{" + replacement + "}") == 2
    assert r"\underline{" + replacement + "}" in masked
    assert mask_table(masked, replacement) == (masked, 0)


def test_layout_commands_and_grouped_header():
    table = r"""\begin{tabular}{p{2.5cm}cr}
    \shortstack{Model\\2026} & 2025 & 2026 \\[2pt]
    \rowcolor{gray!20}\multirow{2}{*}{Model-4} &
    \multicolumn{2}{c}{\textcolor{blue!50}{\textbf{28m 16s}}} \\
    & \hspace{-0.9em}45.6\hspace{-0.4em} & \cellcolor[HTML]{AA1100}52.1 \\
    \end{tabular}"""
    masked, count = mask_table(table, "-")
    assert count == 3
    assert masked == table.replace("28m 16s", "-").replace("45.6", "-").replace(
        "52.1", "-"
    )


def test_sparse_preview_does_not_invent_or_remove_data(monkeypatch):
    source = r"""\begin{table}\caption{Unlisted values match the base row.}
    \begin{tabular}{c|ccc}
    & Depth & Steps & Score\\
    base & 6 & 100K & 25.8\\
    \multirow{2}{*}{(A)} & & & 24.9\\
    & 4 & & 25.5\\
    big & 16 & 300K & \textbf{26.4}\\
    \end{tabular}\end{table}"""
    table = discover(source)[0]
    monkeypatch.setattr("miner.render.compile_tex", Mock(return_value=b"png"))
    normal = render(table, Preamble(source))
    assert normal.masked_cells is None and table.body in normal.doc.tex
    assert normal.original == source
    masked = render(table, Preamble(source), "-")
    assert masked.masked_cells == 9
    assert r"\multirow{2}{*}{(A)} & & & -\\" in masked.doc.tex
    assert "300K" not in masked.original and "100K" not in masked.doc.tex
    assert render(table, Preamble(source)).doc == normal.doc


def test_one_column_and_zero_matches():
    grid = r"\begin{tabular}{r}Latency\\ 1m 20s\\ 2s\\ \end{tabular}"
    masked, count = mask_table(grid, "-")
    assert count == 2 and "Latency" in masked and "20s" not in masked
    assert mask_table(masked, "-") == (masked, 0)

import gzip
import io
import tarfile

import pytest

from miner.source import assemble, clean, local_source, normalize_arxiv, unpack
from miner.tables import discover, mask_values, rows

GRID = r"\begin{tabular}{lr}Name & 2020\\\midrule Test & \textbf{94.2\%}\\\end{tabular}"
TABLE = (
    r"\begin{table*}[ht]\caption[Short]{A \emph{nested {title}}\label{t:a}}"
    + GRID
    + r"\end{table*}"
)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (" 1706.03762 ", "1706.03762"),
        ("arXiv:2312.10101v12", "2312.10101v12"),
        ("https://arxiv.org/abs/1706.03762v7?x=1#foo", "1706.03762v7"),
        ("arxiv.org/abs/0704.0001/", "0704.0001"),
        ("https://arxiv.org/abs/hep-th/9901001v2", "hep-th/9901001v2"),
        ("https://arxiv.org/pdf/1512.03385.pdf", "1512.03385"),
    ],
)
def test_ids(value, expected):
    assert normalize_arxiv(value) == expected


@pytest.mark.parametrize(
    "value",
    [
        "",
        "2100.1111",
        "https://other.org/abs/1706.03762",
        "1706.03762v0",
        "https://arxiv.org/abs/1706.03762/z",
        "../1234567",
        "12.99",
    ],
)
def test_bad_id(value):
    with pytest.raises(ValueError):
        normalize_arxiv(value)


def archive(files):
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w:gz") as tar:
        for name, text in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(text.encode())
            tar.addfile(info, io.BytesIO(text.encode()))
    return stream.getvalue()


def test_project_order_reachable_files_and_cycles():
    data = archive(
        {
            "./draft.tex": TABLE,
            "main.tex": r"\documentclass{article}\begin{document}\input{chapters/a}\include{b}\end{document}"
            + TABLE,
            "chapters/a.tex": r"\input{../main}" + TABLE,
            "b.tex": r"\begin{table}\input{grid.tex}\caption{Second}\end{table}",
            "grid.tex": GRID,
            "../escape.tex": TABLE,
            "large.png": "ignored",
        }
    )
    files = unpack(data)
    assert "../escape.tex" not in files and "large.png" not in files
    found = discover(assemble(files))
    assert [t.caption for t in found] == ["A nested title", "Second"]
    assert found[0].label == "t:a"
    assert found[1].body == GRID


def test_single_file_and_compressed_input():
    for data in (TABLE.encode(), gzip.compress(TABLE.encode())):
        assert len(discover(assemble(unpack(data)))) == 1
    with pytest.raises(ValueError):
        unpack(b"%PDF-1.7")
    with pytest.raises(ValueError):
        unpack(archive({"file.pdf": "text"}))


def test_local_inputs_stay_within_project(tmp_path):
    project = tmp_path / "paper"
    project.mkdir()
    main = project / "entry.tex"
    main.write_text(r"\input{../external}\input{data}")
    (tmp_path / "external.tex").write_text(TABLE)
    (project / "data.tex").write_text(GRID)
    source = local_source(main)
    assert GRID in source and TABLE not in source


def test_ignored_examples_and_comments():
    source = (
        r"\begin{document}"
        + "x" * 110000
        + "\n%"
        + TABLE
        + "\n"
        + r"\begin{verbatim}"
        + TABLE
        + r"\end{verbatim}\iffalse "
        + TABLE
        + r"\fi"
        + r"\begin{figure}"
        + GRID
        + r"\end{figure}"
        + TABLE
        + TABLE
    )
    found = discover(clean(source))
    assert len(found) == 2
    assert all(t.env == "table*" and r"94.2\%" in t.body for t in found)
    assert rows(found[0].body)[0] == ["Name", "2020"]


def test_mixed_float_grid_and_longtable():
    source = (
        r"\begin{sidewaystable}\begin{minipage}{.5\linewidth}"
        + GRID
        + r"\end{minipage}"
        + GRID
        + r"\end{sidewaystable}"
        + r"\begin{longtable}{lc}\caption{A long table}\\ A & B\\\end{longtable}"
        + GRID
    )
    ts = discover(source)
    assert [t.env for t in ts] == ["sidewaystable", "longtable", "tabular"]
    assert ts[0].body.count(GRID) == 2
    assert ts[1].caption == "A long table" and r"\caption" not in ts[1].body


def test_mask_keeps_header_and_format():
    masked = mask_values(GRID, "-")
    assert "2020" in masked and r"\textbf{-}" in masked and "94.2" not in masked
    assert r"\textbf{ }" in mask_values(GRID, " ")
    assert mask_values(GRID + GRID, "-") == masked + masked
    with pytest.raises(ValueError):
        mask_values(GRID, "bad")

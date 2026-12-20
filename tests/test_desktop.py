import json
import sqlite3
from unittest.mock import Mock

import pytest

from miner.app import Desktop
from miner.library import Library
from miner.pdf import fitz, thumbnails
from miner.render import CompileError

TABLE = r"\begin{table}\caption{Sample}\begin{tabular}{lr}Name&Value\\Row&42\\\end{tabular}\end{table}"


@pytest.fixture
def desktop(tmp_path):
    config = tmp_path / "app_config.json"
    config.write_text(json.dumps({"storage_path": str(tmp_path)}))
    return Desktop(config)


def test_selection_cache_notes_and_delete(desktop, monkeypatch):
    get = Mock(return_value=(TABLE + TABLE.replace("Sample", "Second")).encode())
    compile_mock = Mock(return_value=b"preview")
    ai = Mock()
    monkeypatch.setattr("miner.app.download", get)
    monkeypatch.setattr("miner.app.repair", ai)
    monkeypatch.setattr("miner.render.compile_tex", compile_mock)
    first = desktop.scan("https://arxiv.org/abs/1706.03762")
    assert len(first["cards"]) == 2 and desktop.search()["total"] == 0
    desktop.cancel()
    next_scan = desktop.scan("1706.03762")
    get.assert_called_once()
    compile_mock.assert_not_called()
    with pytest.raises(ValueError):
        desktop.extract(first["token"], [0])
    for invalid in ([], [-1], [2], ["1"]):
        with pytest.raises(ValueError):
            desktop.extract(next_scan["token"], invalid)
    result = desktop.extract(next_scan["token"], [1, 1])
    compile_mock.assert_called_once()
    ai.assert_not_called()
    assert result["rendered"] == 1 and desktop.search()["total"] == 1
    tid = result["ids"][0]
    assert desktop.detail(tid)["caption"] == "Second"
    desktop.note(tid, "Important!")
    assert desktop.search("important")["rows"][0]["ordinal"] == 2
    desktop.delete(tid)
    assert desktop.search()["total"] == 0
    assert not list(desktop._lib.images.iterdir())


def test_source_only_is_separate_from_compiled_and_masked(desktop, monkeypatch):
    monkeypatch.setattr("miner.app.download", Mock(return_value=TABLE.encode()))
    monkeypatch.setattr(
        "miner.render.compile_tex", Mock(side_effect=CompileError("invalid"))
    )
    batch = desktop.scan("1706.03762")
    result = desktop.extract(batch["token"], [0], True)
    assert result["rendered"] == 0
    row = desktop.detail(result["ids"][0])
    assert row["method"] == "source" and row["error"] == "invalid"
    assert "42" not in row["original"] + row["latex_code"]


def test_ai_session_only(desktop):
    assert not desktop.settings()["ai"]
    desktop.configure({"ai": True, "api_key": "test-session-value"})
    assert "api_key" not in desktop.settings()
    assert "test-session-value" not in desktop._path.read_text()
    assert not Desktop(desktop._path).settings()["ai"]
    with pytest.raises(ValueError):
        desktop.configure({"base_url": "https://example.org/test"})


def test_old_database_migration(tmp_path):
    conn = sqlite3.connect(tmp_path / "library.db")
    conn.execute("""CREATE TABLE tables (id INTEGER PRIMARY KEY, arxiv_id TEXT, latex_code TEXT,
                     note TEXT, image_filename TEXT, created_at TEXT)""")
    conn.execute(
        "INSERT INTO tables VALUES(1, 'paper', 'latex', 'old note', 'gone.png','2020')"
    )
    conn.commit()
    conn.close()
    lib = Library(str(tmp_path))
    assert lib.search("old")["total"] == 1
    assert lib.detail(1)["image"] == ""
    assert lib.detail(1)["latex_code"] == "latex"
    lib.note(1, "new note")
    assert lib.detail(1)["note"] == "new note"


def test_pdf_uses_caption_and_cells_not_ordinals():
    with fitz.open() as pdf:
        page = pdf.new_page()
        page.insert_text((72, 70), "Name              Value\nSample               42")
        page.insert_text((72, 105), "Table 7 | Some unique caption.")
        data = pdf.tobytes()
    cards = [
        {"index": 0, "caption": "Another description", "rows": [["Sample", "42"]]},
        {"index": 1, "caption": "Some unique caption", "rows": [["Sample", "42"]]},
    ]
    shots = thumbnails(data, cards)
    assert list(shots) == [1] and shots[1]["page"] == 1
    assert thumbnails(data, cards, lambda: True) == {}

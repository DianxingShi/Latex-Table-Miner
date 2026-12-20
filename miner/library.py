"""SQLite library compatible with the original seven-column tables schema."""

from __future__ import annotations

import base64
import io
import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from PIL import Image

from .render import Result
from .tables import Table, rows

DEFAULT = {
    "storage_path": str(Path.home() / "LT Miner"),
    "provider": "OpenAI",
    "base_url": "https://api.openai.com/v1",
    "model": "gpt-4o-mini",
    "clean_char": "-",
    "language": "CN",
}


@lru_cache(maxsize=96)
def _thumbnail(path: Path, modified: int) -> str:
    """Cache downscaled previews by path and modification time, never full papers."""
    with Image.open(path) as image:
        image.thumbnail((820, 520), Image.Resampling.LANCZOS, reducing_gap=2)
        out = io.BytesIO()
        image.save(out, "PNG", compress_level=2)
        return base64.b64encode(out.getvalue()).decode("ascii")


def load_config(path: Path) -> dict:
    config = DEFAULT.copy()
    if path.is_file():
        saved = json.loads(path.read_text(encoding="utf-8-sig"))
        config.update(
            {k: v for k, v in saved.items() if k in DEFAULT or k == "api_key"}
        )
    if not config["storage_path"]:
        config["storage_path"] = DEFAULT["storage_path"]
    return config


def persist(path: Path, config: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(
        json.dumps({k: config[k] for k in DEFAULT}, indent=2), encoding="utf-8"
    )
    temp.replace(path)


class Library:
    def __init__(self, root: str):
        self.root = Path(root).resolve()
        self.images = self.root / "images"
        self.images.mkdir(parents=True, exist_ok=True)
        with self.connect() as conn:
            conn.execute("""CREATE TABLE IF NOT EXISTS tables (
                id INTEGER PRIMARY KEY AUTOINCREMENT, arxiv_id TEXT, latex_code TEXT,
                packages TEXT, note TEXT, image_filename TEXT, created_at TEXT)""")
            if "packages" not in {
                r["name"] for r in conn.execute("PRAGMA table_info(tables)")
            }:
                conn.execute("ALTER TABLE tables ADD COLUMN packages TEXT")
            conn.execute("""CREATE TABLE IF NOT EXISTS details (
                id INTEGER PRIMARY KEY REFERENCES tables(id) ON DELETE CASCADE,
                ordinal INTEGER, caption TEXT, label TEXT, original TEXT, method TEXT, error TEXT)""")
            # Leave both previous schemas unchanged, so older builds can still add records.
            conn.execute("""CREATE TABLE IF NOT EXISTS preview_info (
                id INTEGER PRIMARY KEY REFERENCES tables(id) ON DELETE CASCADE,
                masked_cells INTEGER, pdf_page INTEGER)""")
            conn.execute(
                "CREATE INDEX IF NOT EXISTS by_date ON tables(created_at DESC)"
            )

    @contextmanager
    def connect(self):
        conn = sqlite3.connect(self.root / "library.db")
        try:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys=ON")
            with conn:
                yield conn
        finally:
            conn.close()

    def add(
        self,
        paper: str,
        ordinal: int,
        table: Table,
        result: Result,
        created_at=None,
        *,
        pdf_page=None,
    ) -> int:
        filename = uuid.uuid4().hex + ".png" if result.image else ""
        image = self.images / filename
        try:
            if result.image:
                image.write_bytes(result.image)
            with self.connect() as conn:
                tid = conn.execute(
                    """INSERT INTO tables
                    (arxiv_id, latex_code, packages, note, image_filename, created_at)
                    VALUES (?, ?, ?, '', ?, ?)""",
                    (
                        paper,
                        result.doc.tex,
                        ",".join(result.doc.packages),
                        filename,
                        created_at or datetime.now().isoformat(),
                    ),
                ).lastrowid
                conn.execute(
                    "INSERT INTO details VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (
                        tid,
                        ordinal,
                        table.caption,
                        table.label,
                        result.original,
                        result.method,
                        result.error,
                    ),
                )
                if result.masked_cells is not None or pdf_page:
                    conn.execute(
                        "INSERT INTO preview_info (id,masked_cells,pdf_page) VALUES (?,?,?)",
                        (tid, result.masked_cells, pdf_page),
                    )
            return tid
        except Exception:
            if filename:
                image.unlink(missing_ok=True)
            raise

    def search(self, query="", offset=0):
        params = (query.strip(),) * 4
        join = """ FROM tables t LEFT JOIN details d ON d.id=t.id
            WHERE instr(lower(t.arxiv_id),lower(?)) OR instr(lower(t.note),lower(?))
            OR instr(lower(d.caption),lower(?)) OR instr(lower(d.label),lower(?))"""
        with self.connect() as conn:
            total = conn.execute("SELECT COUNT(*)" + join, params).fetchone()[0]
            rows = conn.execute(
                """SELECT t.id,t.arxiv_id,t.created_at,substr(t.note,1,120) note,
                d.ordinal,substr(d.caption,1,160) caption,d.label,d.method"""
                + join
                + " ORDER BY t.created_at DESC,d.ordinal,t.id DESC LIMIT 50 OFFSET ?",
                (*params, offset),
            )
            return {"total": total, "rows": [dict(r) for r in rows]}

    def _image(self, name):
        if name and Path(name).name == name:
            path = self.images / name
            if path.is_file() and not path.is_symlink():
                return path

    def gallery_images(self, ids, large=False):
        """Load only the visible grid's images, or one original on hover."""
        if (
            not isinstance(ids, list)
            or not 1 <= len(ids) <= (1 if large else 8)
            or any(type(tid) is not int for tid in ids)
        ):
            raise ValueError("Invalid gallery selection")
        marks = ",".join("?" for _ in ids)
        with self.connect() as conn:
            files = conn.execute(
                f"SELECT id, image_filename FROM tables WHERE id IN ({marks})", ids
            ).fetchall()
            result = {}
            for row in files:
                tid = row["id"]
                try:
                    path = self._image(row["image_filename"])
                    if path:
                        image = (
                            base64.b64encode(path.read_bytes()).decode("ascii")
                            if large
                            else _thumbnail(path, path.stat().st_mtime_ns)
                        )
                        result[tid] = {"image": image}
                        continue
                except (OSError, ValueError, Image.DecompressionBombError):
                    pass
                # A source-only entry still opens the inspector. Its sketch comes
                # from the saved (possibly masked) body, never the original PDF.
                if not large:
                    saved = conn.execute(
                        "SELECT latex_code FROM tables WHERE id=?", (tid,)
                    ).fetchone()
                    if saved:
                        result[tid] = {"rows": rows(saved[0] or "")}
            return result

    def detail(self, tid):
        with self.connect() as conn:
            row = conn.execute(
                """SELECT t.*,d.ordinal,d.caption,d.label,d.method,d.original,d.error,
                p.masked_cells,p.pdf_page FROM tables t LEFT JOIN details d ON d.id=t.id
                LEFT JOIN preview_info p ON p.id=t.id WHERE t.id=?""",
                (tid,),
            ).fetchone()
            if not row:
                raise ValueError("Table no longer exists")
            data = dict(row)
        path = self._image(data.pop("image_filename"))
        data["image"] = (
            base64.b64encode(path.read_bytes()).decode("ascii") if path else ""
        )
        return data

    def note(self, tid, text):
        with self.connect() as conn:
            conn.execute("UPDATE tables SET note=? WHERE id=?", (text, tid))

    def delete(self, tid):
        with self.connect() as conn:
            row = conn.execute(
                "SELECT image_filename FROM tables WHERE id=?", (tid,)
            ).fetchone()
            if not row:
                return
            conn.execute("DELETE FROM tables WHERE id=?", (tid,))
        path = self._image(row[0])
        if path:
            path.unlink(missing_ok=True)

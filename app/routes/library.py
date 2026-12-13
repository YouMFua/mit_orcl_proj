"""The library: papers a key has saved, with notes, tags and a read flag (CRUD).

Every query filters by key_id, so one key never sees another key's library.
"""
import json
import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field

from app import db, papers
from app.auth import require_key
from app.routes.papers import Source

router = APIRouter(prefix="/library", tags=["library"])


class NewItem(BaseModel):
    source: Source = "arxiv"
    paper_id: str = Field(examples=["2612.12701v1"])
    note: str = Field("", max_length=2000)
    tags: list[str] = Field(default_factory=list, max_length=20)


class ItemUpdate(BaseModel):
    """Only the fields you send are changed."""
    note: str | None = Field(None, max_length=2000)
    tags: list[str] | None = Field(None, max_length=20)
    read: bool | None = None


def _clean_tags(tags: list[str]) -> list[str]:
    """Lowercase, trimmed, no empties or duplicates, order kept."""
    return list(dict.fromkeys(t.strip().lower() for t in tags if t.strip()))


def _to_json(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "paper": json.loads(row["paper"]),
        "note": row["note"],
        "tags": json.loads(row["tags"]),
        "read": bool(row["is_read"]),
        "added_at": row["added_at"],
        "updated_at": row["updated_at"],
    }


def _get_row(conn: sqlite3.Connection, item_id: int, key_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM library WHERE id = ? AND key_id = ?", (item_id, key_id)).fetchone()
    if row is None:
        raise HTTPException(404, f"No library item {item_id}")
    return row


@router.post("", status_code=201)
async def add_item(item: NewItem, key: dict = Depends(require_key)):
    """Save a paper. The paper is looked up first, so the id must exist (404 if not)."""
    paper = await papers.get(item.source, item.paper_id)
    if paper is None:
        raise HTTPException(404, f"No {item.source} paper with id {item.paper_id}")
    try:
        with db.connect() as conn:
            cur = conn.execute(
                "INSERT INTO library (key_id, source, paper_id, paper, note, tags) VALUES (?, ?, ?, ?, ?, ?)",
                (key["id"], item.source, item.paper_id, json.dumps(paper, ensure_ascii=False),
                 item.note, json.dumps(_clean_tags(item.tags))),
            )
            return _to_json(_get_row(conn, cur.lastrowid, key["id"]))
    except sqlite3.IntegrityError:
        raise HTTPException(409, "This paper is already in your library")


@router.get("")
def list_items(
    tag: str | None = Query(None, description="only items with this tag"),
    read: bool | None = Query(None, description="true: read only, false: unread only"),
    key: dict = Depends(require_key),
):
    """Your saved papers, newest first."""
    sql, args = "SELECT * FROM library WHERE key_id = ?", [key["id"]]
    if read is not None:
        sql += " AND is_read = ?"
        args.append(int(read))
    with db.connect() as conn:
        rows = conn.execute(sql + " ORDER BY added_at DESC, id DESC", args).fetchall()
    items = [_to_json(r) for r in rows]
    if tag:
        items = [i for i in items if tag.strip().lower() in i["tags"]]
    return items


@router.get("/{item_id}")
def get_item(item_id: int, key: dict = Depends(require_key)):
    """One saved paper."""
    with db.connect() as conn:
        return _to_json(_get_row(conn, item_id, key["id"]))


@router.patch("/{item_id}")
def update_item(item_id: int, changes: ItemUpdate, key: dict = Depends(require_key)):
    """Change the note, tags or read flag of a saved paper."""
    sets, args = [], []
    if changes.note is not None:
        sets.append("note = ?"); args.append(changes.note)
    if changes.tags is not None:
        sets.append("tags = ?"); args.append(json.dumps(_clean_tags(changes.tags)))
    if changes.read is not None:
        sets.append("is_read = ?"); args.append(int(changes.read))
    with db.connect() as conn:
        _get_row(conn, item_id, key["id"])  # 404 if it isn't ours
        if sets:
            conn.execute(
                f"UPDATE library SET {', '.join(sets)}, updated_at = datetime('now') WHERE id = ?",
                [*args, item_id],
            )
        return _to_json(_get_row(conn, item_id, key["id"]))


@router.delete("/{item_id}", status_code=204)
def delete_item(item_id: int, key: dict = Depends(require_key)):
    """Remove a paper from the library."""
    with db.connect() as conn:
        _get_row(conn, item_id, key["id"])
        conn.execute("DELETE FROM library WHERE id = ?", (item_id,))
    return Response(status_code=204)

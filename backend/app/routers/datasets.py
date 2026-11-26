import uuid
from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from PIL import Image

from ..core import config
from ..core.security import current_user
from ..db.database import db
from ..schemas import DatasetIn, ok
from ..services import ingest

router = APIRouter(prefix="/api/datasets", tags=["datasets"], dependencies=[Depends(current_user)])


def _ds(c, dataset_id: str):
    row = c.execute("SELECT * FROM datasets WHERE id=?", (dataset_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Không tìm thấy dataset")
    return row


def _ds_json(c, row) -> dict:
    s = c.execute("SELECT COUNT(*) n, COALESCE(SUM(size),0) sz FROM items WHERE dataset_id=?", (row["id"],)).fetchone()
    jobs = c.execute("SELECT COUNT(*) FROM jobs WHERE dataset_id=?", (row["id"],)).fetchone()[0]
    return {"id": row["id"], "name": row["name"], "type": row["type"], "created_at": row["created_at"],
            "item_count": s["n"], "total_size": s["sz"], "job_count": jobs}


@router.post("", status_code=201)
def create_dataset(body: DatasetIn):
    did = uuid.uuid4().hex[:12]
    with db() as c:
        c.execute("INSERT INTO datasets(id, name, type) VALUES(?,?,?)", (did, body.name.strip(), body.type))
        return ok(_ds_json(c, _ds(c, did)))


@router.get("")
def list_datasets():
    with db() as c:
        rows = c.execute("SELECT * FROM datasets ORDER BY created_at DESC, rowid DESC").fetchall()
        return ok([_ds_json(c, r) for r in rows])


@router.get("/{dataset_id}")
def get_dataset(dataset_id: str):
    with db() as c:
        return ok(_ds_json(c, _ds(c, dataset_id)))


@router.delete("/{dataset_id}")
def delete_dataset(dataset_id: str):
    with db() as c:
        _ds(c, dataset_id)
        if c.execute("SELECT 1 FROM jobs WHERE dataset_id=? AND status IN ('pending','running')", (dataset_id,)).fetchone():
            raise HTTPException(409, "Dataset đang có job chạy, hãy dừng job trước")
        job_ids = [r["id"] for r in c.execute("SELECT id FROM jobs WHERE dataset_id=?", (dataset_id,))]
        c.execute("DELETE FROM datasets WHERE id=?", (dataset_id,))
    ingest.remove_dataset_files(dataset_id, job_ids)
    return ok({"deleted": dataset_id})


@router.post("/{dataset_id}/items", status_code=201)
def upload_items(dataset_id: str, files: List[UploadFile] = File(...), text_column: Optional[str] = Form(None)):
    with db() as c:
        ds = _ds(c, dataset_id)
    result = {"added": 0, "skipped": 0, "errors": []}
    for f in files:
        try:
            if ds["type"] == "image":
                ingest.ingest_images(dataset_id, f.filename or "file", f.file, result)
            else:
                ingest.ingest_text(dataset_id, f.filename or "file", f.file, text_column or None, result)
        except ValueError as ex:
            result["skipped"] += 1
            result["errors"].append(f"{f.filename}: {ex}")
        except Exception as ex:  # noqa: BLE001  (json/csv hỏng...)
            result["skipped"] += 1
            result["errors"].append(f"{f.filename}: không đọc được ({type(ex).__name__})")
    if result["added"] == 0 and result["errors"]:
        raise HTTPException(400, "; ".join(result["errors"][:3]))
    return ok(result)


def _item_json(r, with_full_text=False) -> dict:
    d = {"id": r["id"], "filename": r["filename"], "size": r["size"], "width": r["width"], "height": r["height"]}
    if r["text"] is not None:
        d["text"] = r["text"] if with_full_text else r["text"][:1000]
        d["truncated"] = (not with_full_text) and len(r["text"]) > 1000
    return d


@router.get("/{dataset_id}/items")
def list_items(dataset_id: str, page: int = Query(1, ge=1), size: int = Query(24, ge=1, le=200), q: Optional[str] = None):
    with db() as c:
        _ds(c, dataset_id)
        where, args = "dataset_id=?", [dataset_id]
        if q:
            where += " AND (text LIKE ? OR filename LIKE ?)"
            args += [f"%{q}%", f"%{q}%"]
        total = c.execute(f"SELECT COUNT(*) FROM items WHERE {where}", args).fetchone()[0]
        rows = c.execute(f"SELECT * FROM items WHERE {where} ORDER BY id LIMIT ? OFFSET ?",
                         (*args, size, (page - 1) * size)).fetchall()
        return ok({"items": [_item_json(r) for r in rows], "total": total, "page": page, "size": size})


def _item(c, dataset_id, item_id):
    r = c.execute("SELECT * FROM items WHERE id=? AND dataset_id=?", (item_id, dataset_id)).fetchone()
    if not r:
        raise HTTPException(404, "Không tìm thấy mẫu dữ liệu")
    return r


@router.get("/{dataset_id}/items/{item_id}")
def get_item(dataset_id: str, item_id: int):
    with db() as c:
        return ok(_item_json(_item(c, dataset_id, item_id), with_full_text=True))


@router.get("/{dataset_id}/items/{item_id}/file")
def get_item_file(dataset_id: str, item_id: int):
    with db() as c:
        r = _item(c, dataset_id, item_id)
    if not r["path"] or not Path(r["path"]).exists():
        raise HTTPException(404, "Mẫu này không có tệp ảnh")
    return FileResponse(r["path"], filename=r["filename"], content_disposition_type="inline")


@router.get("/{dataset_id}/items/{item_id}/thumb")
def get_item_thumb(dataset_id: str, item_id: int):
    with db() as c:
        r = _item(c, dataset_id, item_id)
    if not r["path"] or not Path(r["path"]).exists():
        raise HTTPException(404, "Mẫu này không có tệp ảnh")
    thumb = config.THUMBS / dataset_id / f"{item_id}.jpg"
    if not thumb.exists():
        thumb.parent.mkdir(parents=True, exist_ok=True)
        with Image.open(r["path"]) as im:
            im.draft("RGB", (512, 512))
            im = im.convert("RGBA") if "A" in im.mode else im.convert("RGB")
            im.thumbnail((256, 256))
            bg = Image.new("RGB", im.size, (255, 255, 255))
            bg.paste(im, mask=im.getchannel("A") if im.mode == "RGBA" else None)
            bg.save(thumb, "JPEG", quality=80)
    return FileResponse(thumb, media_type="image/jpeg", headers={"Cache-Control": "max-age=86400"})


@router.delete("/{dataset_id}/items/{item_id}")
def delete_item(dataset_id: str, item_id: int):
    with db() as c:
        r = _item(c, dataset_id, item_id)
        c.execute("DELETE FROM items WHERE id=?", (item_id,))
    if r["path"]:
        Path(r["path"]).unlink(missing_ok=True)
        (config.THUMBS / dataset_id / f"{item_id}.jpg").unlink(missing_ok=True)
    return ok({"deleted": item_id})

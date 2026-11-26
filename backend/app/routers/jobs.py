import json
import uuid
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse, StreamingResponse

from ..augmentation.pipeline import build_plan
from ..core import config
from ..core.security import current_user
from ..db.database import db
from ..schemas import JobIn, ok
from ..services import export_service
from ..services.job_runner import CANCEL, start_job

router = APIRouter(prefix="/api", tags=["jobs"], dependencies=[Depends(current_user)])


def _job_json(c, r) -> dict:
    n = c.execute("SELECT COUNT(*) FROM results WHERE job_id=?", (r["id"],)).fetchone()[0]
    return {"id": r["id"], "dataset_id": r["dataset_id"], "status": r["status"], "progress": r["progress"],
            "total": r["total"], "done": r["done"], "failed": r["failed"], "error": r["error"],
            "config": json.loads(r["config"]), "created_at": r["created_at"], "finished_at": r["finished_at"],
            "result_count": n}


def _job(c, job_id):
    r = c.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
    if not r:
        raise HTTPException(404, "Không tìm thấy job")
    return r


@router.post("/datasets/{dataset_id}/jobs", status_code=201)
def create_job(dataset_id: str, body: JobIn):
    with db() as c:
        ds = c.execute("SELECT * FROM datasets WHERE id=?", (dataset_id,)).fetchone()
        if not ds:
            raise HTTPException(404, "Không tìm thấy dataset")
        cfg = body.model_dump()
        try:
            build_plan(ds["type"], cfg)
        except ValueError as ex:
            raise HTTPException(400, str(ex))
        n = c.execute("SELECT COUNT(*) FROM items WHERE dataset_id=?", (dataset_id,)).fetchone()[0]
        if n == 0:
            raise HTTPException(400, "Dataset chưa có dữ liệu")
        jid = uuid.uuid4().hex[:12]
        c.execute("INSERT INTO jobs(id, dataset_id, status, config) VALUES(?,?,?,?)", (jid, dataset_id, "pending", json.dumps(cfg)))
        out = _job_json(c, _job(c, jid))
    start_job(jid)
    return ok(out)


@router.get("/datasets/{dataset_id}/jobs")
def list_jobs(dataset_id: str):
    with db() as c:
        rows = c.execute("SELECT * FROM jobs WHERE dataset_id=? ORDER BY created_at DESC, rowid DESC", (dataset_id,)).fetchall()
        return ok([_job_json(c, r) for r in rows])


@router.get("/jobs/{job_id}")
def get_job(job_id: str):
    with db() as c:
        return ok(_job_json(c, _job(c, job_id)))


@router.post("/jobs/{job_id}/cancel")
def cancel_job(job_id: str):
    with db() as c:
        r = _job(c, job_id)
    if r["status"] in ("pending", "running"):
        CANCEL.add(job_id)
    return ok({"id": job_id, "cancelling": r["status"] in ("pending", "running")})


@router.delete("/jobs/{job_id}")
def delete_job(job_id: str):
    import shutil
    with db() as c:
        r = _job(c, job_id)
        if r["status"] in ("pending", "running"):
            raise HTTPException(409, "Job đang chạy, hãy dừng job trước khi xoá")
        c.execute("DELETE FROM jobs WHERE id=?", (job_id,))
    shutil.rmtree(config.OUTPUTS / job_id, ignore_errors=True)
    (config.EXPORTS / f"{job_id}.zip").unlink(missing_ok=True)
    return ok({"deleted": job_id})


@router.get("/jobs/{job_id}/results")
def job_results(job_id: str, page: int = Query(1, ge=1), size: int = Query(24, ge=1, le=200)):
    with db() as c:
        _job(c, job_id)
        total = c.execute("SELECT COUNT(*) FROM results WHERE job_id=?", (job_id,)).fetchone()[0]
        rows = c.execute("SELECT id, source_id, filename, text, ops FROM results WHERE job_id=? ORDER BY id LIMIT ? OFFSET ?",
                         (job_id, size, (page - 1) * size)).fetchall()
    items = [{"id": r["id"], "source_id": r["source_id"], "filename": r["filename"],
              "text": (r["text"] or "")[:1000] if r["text"] is not None else None,
              "ops": json.loads(r["ops"] or "[]")} for r in rows]
    return ok({"items": items, "total": total, "page": page, "size": size})


@router.get("/jobs/{job_id}/results/{result_id}/file")
def result_file(job_id: str, result_id: int):
    with db() as c:
        r = c.execute("SELECT filename FROM results WHERE id=? AND job_id=?", (result_id, job_id)).fetchone()
    if not r or not r["filename"] or not (config.OUTPUTS / job_id / r["filename"]).exists():
        raise HTTPException(404, "Không tìm thấy kết quả")
    return FileResponse(config.OUTPUTS / job_id / r["filename"], content_disposition_type="inline")


@router.get("/jobs/{job_id}/download")
def download(job_id: str, include_original: Optional[bool] = None, format: str = Query("csv", pattern="^(csv|json)$")):
    with db() as c:
        job = _job(c, job_id)
        ds = c.execute("SELECT type FROM datasets WHERE id=?", (job["dataset_id"],)).fetchone()
    if job["status"] not in ("done", "cancelled"):
        raise HTTPException(409, "Job chưa hoàn tất")
    if include_original is None:
        include_original = bool(json.loads(job["config"]).get("include_original", True))
    if ds["type"] == "image":
        path = export_service.build_image_zip(job_id, include_original)
        return FileResponse(path, media_type="application/zip", filename=f"augmented_{job_id}.zip")
    media = "text/csv; charset=utf-8" if format == "csv" else "application/json"
    return StreamingResponse(export_service.stream_text(job_id, format, include_original), media_type=media,
                             headers={"Content-Disposition": f'attachment; filename="augmented_{job_id}.{format}"'})

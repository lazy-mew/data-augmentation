import json
import random
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ..augmentation.image_ops import load_image, save_image
from ..augmentation.pipeline import build_plan, generate
from ..core import config
from ..db.database import db
from .ingest import safe_name

CANCEL: set = set()


def start_job(job_id: str) -> None:
    threading.Thread(target=run_job, args=(job_id,), daemon=True).start()


def _set(job_id: str, **kw) -> None:
    cols = ", ".join(f"{k}=?" for k in kw)
    with db() as c:
        c.execute(f"UPDATE jobs SET {cols} WHERE id=?", (*kw.values(), job_id))


def run_job(job_id: str) -> None:
    try:
        with db() as c:
            job = c.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
            ds = c.execute("SELECT * FROM datasets WHERE id=?", (job["dataset_id"],)).fetchone()
        cfg = json.loads(job["config"])
        plan = build_plan(ds["type"], cfg)
        _set(job_id, status="running")
        failed = (_run_images if ds["type"] == "image" else _run_text)(job_id, ds["id"], cfg, plan)
        if job_id in CANCEL:
            _set(job_id, status="cancelled", finished_at=time.strftime("%Y-%m-%d %H:%M:%S"))
        else:
            _set(job_id, status="done", progress=1.0, failed=failed,
                 finished_at=time.strftime("%Y-%m-%d %H:%M:%S"),
                 error=f"{failed} mục bị lỗi và bị bỏ qua" if failed else None)
    except Exception as ex:  # noqa: BLE001
        try:
            _set(job_id, status="failed", error=str(ex)[:500], finished_at=time.strftime("%Y-%m-%d %H:%M:%S"))
        except Exception:
            pass
    finally:
        CANCEL.discard(job_id)


def _select(c, dataset_id, cfg, cols):
    sql = f"SELECT {cols} FROM items WHERE dataset_id=?"
    args = [dataset_id]
    ids = cfg.get("item_ids")
    if ids:
        sql += f" AND id IN ({','.join('?' * len(ids))})"
        args += ids
    return sql + " ORDER BY id", args


def _run_text(job_id, dataset_id, cfg, plan) -> int:
    rng = random.Random(cfg.get("seed"))
    with db() as rc, db() as wc:
        sql, args = _select(rc, dataset_id, cfg, "id, text")
        total = rc.execute(sql.replace("SELECT id, text", "SELECT COUNT(*)").replace(" ORDER BY id", ""), args).fetchone()[0]
        _set(job_id, total=total)
        batch, last, done = [], time.time(), 0
        for row in rc.execute(sql, args):
            if job_id in CANCEL:
                break
            for text, ops in generate(plan, cfg, row["text"], rng):
                batch.append((job_id, row["id"], None, text, json.dumps(ops)))
            done += 1
            if len(batch) >= 2000 or time.time() - last > 0.7:
                wc.executemany("INSERT INTO results(job_id, source_id, filename, text, ops) VALUES(?,?,?,?,?)", batch)
                wc.execute("UPDATE jobs SET done=?, progress=? WHERE id=?", (done, done / max(total, 1), job_id))
                wc.commit()
                batch, last = [], time.time()
        wc.executemany("INSERT INTO results(job_id, source_id, filename, text, ops) VALUES(?,?,?,?,?)", batch)
        wc.execute("UPDATE jobs SET done=?, progress=? WHERE id=?", (done, done / max(total, 1), job_id))
    return 0


def _run_images(job_id, dataset_id, cfg, plan) -> int:
    out_dir = config.OUTPUTS / job_id
    out_dir.mkdir(parents=True, exist_ok=True)
    base_seed = cfg["seed"] if cfg.get("seed") is not None else random.randrange(1 << 30)
    with db() as rc:
        sql, args = _select(rc, dataset_id, cfg, "id, filename, path")
        rows = rc.execute(sql, args).fetchall()
    _set(job_id, total=len(rows))

    def work(row):
        if job_id in CANCEL:
            return row["id"], None
        try:
            rng = random.Random(base_seed + row["id"])
            img = load_image(row["path"])
            ext = Path(row["filename"]).suffix
            stem = safe_name(Path(row["filename"]).stem)[:60]
            saved = []
            for k, (res, ops) in enumerate(generate(plan, cfg, img, rng), 1):
                p = save_image(res, out_dir / f"{row['id']}_{stem}_aug{k}", ext)
                saved.append((p.name, ops))
            return row["id"], saved
        except Exception:  # noqa: BLE001
            return row["id"], "error"

    failed, done, last = 0, 0, time.time()
    workers = max(1, min(4, (__import__("os").cpu_count() or 2)))
    with db() as wc, ThreadPoolExecutor(max_workers=workers) as ex:
        for sid, saved in ex.map(work, rows):
            done += 1
            if saved == "error":
                failed += 1
            elif saved:
                wc.executemany("INSERT INTO results(job_id, source_id, filename, ops) VALUES(?,?,?,?)",
                               [(job_id, sid, n, json.dumps(o)) for n, o in saved])
            if time.time() - last > 0.5 or done == len(rows):
                wc.execute("UPDATE jobs SET done=?, progress=?, failed=? WHERE id=?",
                           (done, done / max(len(rows), 1), failed, job_id))
                wc.commit()
                last = time.time()
    return failed

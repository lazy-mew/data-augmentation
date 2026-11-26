import csv
import io
import json
import zipfile
from pathlib import Path

from ..core import config
from ..db.database import db


def build_image_zip(job_id: str, include_original: bool) -> Path:
    path = config.EXPORTS / f"{job_id}.zip"
    out_dir = config.OUTPUTS / job_id
    manifest = io.StringIO()
    w = csv.writer(manifest)
    w.writerow(["file", "type", "source_id", "source_file", "ops"])
    with db() as c, zipfile.ZipFile(path, "w", zipfile.ZIP_STORED, allowZip64=True) as zf:
        rows = c.execute("""SELECT r.filename, r.source_id, r.ops, i.filename AS src
                            FROM results r LEFT JOIN items i ON i.id=r.source_id
                            WHERE r.job_id=? ORDER BY r.id""", (job_id,)).fetchall()
        for r in rows:
            f = out_dir / r["filename"]
            if f.exists():
                zf.write(f, f"augmented/{r['filename']}")
                w.writerow([f"augmented/{r['filename']}", "augmented", r["source_id"], r["src"],
                            "+".join(json.loads(r["ops"] or "[]"))])
        if include_original:
            for o in c.execute("""SELECT DISTINCT i.id, i.filename, i.path FROM results r
                                  JOIN items i ON i.id=r.source_id WHERE r.job_id=? ORDER BY i.id""", (job_id,)):
                if Path(o["path"]).exists():
                    name = f"original/{o['id']}_{o['filename']}"
                    zf.write(o["path"], name)
                    w.writerow([name, "original", o["id"], o["filename"], ""])
        zf.writestr("manifest.csv", "\ufeff" + manifest.getvalue())
    return path


def stream_text(job_id: str, fmt: str, include_original: bool):
    """Sinh file csv/json theo luồng (không nạp hết vào RAM)."""
    def rows():
        with db() as c:
            if include_original:
                for o in c.execute("""SELECT DISTINCT i.id, i.text FROM results r
                                      JOIN items i ON i.id=r.source_id WHERE r.job_id=? ORDER BY i.id""", (job_id,)):
                    yield {"source_id": o["id"], "type": "original", "text": o["text"], "ops": ""}
            for r in c.execute("SELECT source_id, text, ops FROM results WHERE job_id=? ORDER BY id", (job_id,)):
                yield {"source_id": r["source_id"], "type": "augmented", "text": r["text"],
                       "ops": "+".join(json.loads(r["ops"] or "[]"))}

    if fmt == "json":
        yield b"["
        first = True
        for row in rows():
            yield (("" if first else ",\n") + json.dumps(row, ensure_ascii=False)).encode("utf-8")
            first = False
        yield b"]"
    else:
        yield "\ufeff".encode("utf-8")  # BOM để Excel đọc đúng tiếng Việt
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=["source_id", "type", "text", "ops"])
        w.writeheader()
        n = 0
        for row in rows():
            w.writerow(row)
            n += 1
            if n % 1000 == 0:
                yield buf.getvalue().encode("utf-8")
                buf.seek(0)
                buf.truncate()
        yield buf.getvalue().encode("utf-8")

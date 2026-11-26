import base64
import io
import random
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException

from ..augmentation.base import REGISTRY
from ..augmentation.image_ops import load_image
from ..augmentation.pipeline import build_plan, generate
from ..core.security import current_user
from ..db.database import db
from ..schemas import PreviewIn, ok

router = APIRouter(prefix="/api", tags=["augment"], dependencies=[Depends(current_user)])


@router.get("/augmentations")
def list_augmentations(type: Optional[str] = None):
    return ok([a.schema() for a in REGISTRY.values() if type in (None, a.media)])


def _data_url(img) -> str:
    buf = io.BytesIO()
    if img.mode == "RGBA":
        img.save(buf, "PNG")
        mime = "image/png"
    else:
        img.save(buf, "JPEG", quality=85)
        mime = "image/jpeg"
    return f"data:{mime};base64,{base64.b64encode(buf.getvalue()).decode()}"


@router.post("/datasets/{dataset_id}/augment/preview")
def preview(dataset_id: str, body: PreviewIn):
    with db() as c:
        ds = c.execute("SELECT * FROM datasets WHERE id=?", (dataset_id,)).fetchone()
        if not ds:
            raise HTTPException(404, "Không tìm thấy dataset")
        if body.item_id is not None:
            item = c.execute("SELECT * FROM items WHERE id=? AND dataset_id=?", (body.item_id, dataset_id)).fetchone()
        else:
            item = c.execute("SELECT * FROM items WHERE dataset_id=? ORDER BY RANDOM() LIMIT 1", (dataset_id,)).fetchone()
    if not item and not (ds["type"] == "text" and body.text):
        raise HTTPException(400, "Dataset chưa có dữ liệu để xem thử")

    cfg = body.pipeline.model_dump()
    cfg["copies"] = min(cfg["copies"], 4)
    try:
        plan = build_plan(ds["type"], cfg)
    except ValueError as ex:
        raise HTTPException(400, str(ex))
    rng = random.Random(cfg.get("seed"))

    if ds["type"] == "text":
        source = body.text or item["text"]
        res = generate(plan, cfg, source, rng)
        return ok({"type": "text", "source": {"item_id": item["id"] if item and not body.text else None, "text": source},
                   "results": [{"text": t, "ops": o} for t, o in res]})

    img = load_image(item["path"])
    img.thumbnail((768, 768))
    res = generate(plan, cfg, img, rng)
    return ok({"type": "image", "source": {"item_id": item["id"], "filename": item["filename"]},
               "results": [{"image": _data_url(r), "ops": o} for r, o in res]})

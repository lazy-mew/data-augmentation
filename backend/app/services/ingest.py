"""Nhận file upload (ảnh/zip/txt/csv/json/jsonl) -> lưu đĩa + ghi metadata. Đọc/ghi theo luồng để chịu được ~1GB."""
import csv
import io
import json
import re
import shutil
import uuid
import zipfile
from pathlib import Path
from typing import Dict, List, Optional

from PIL import Image

from ..core import config
from ..db.database import db

csv.field_size_limit(1 << 28)
CHUNK = 1024 * 1024


def safe_name(name: str) -> str:
    name = Path(name.replace("\\", "/")).name
    return re.sub(r"[^\w.\-]+", "_", name, flags=re.UNICODE)[:120] or "file"


def _copy_limited(src, dest: Path, limit: int) -> int:
    size = 0
    with open(dest, "wb") as f:
        while True:
            buf = src.read(CHUNK)
            if not buf:
                break
            size += len(buf)
            if size > limit:
                f.close()
                dest.unlink(missing_ok=True)
                raise ValueError(f"vượt giới hạn {limit // (1024 * 1024)}MB")
            f.write(buf)
    return size


def _add_image(c, dataset_id: str, src, display_name: str, ext: str, limit: int) -> None:
    folder = config.UPLOADS / dataset_id
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / f"{uuid.uuid4().hex}{ext}"
    size = _copy_limited(src, dest, limit)
    try:
        with Image.open(dest) as im:
            w, h = im.size
            im.verify()
    except Exception:
        dest.unlink(missing_ok=True)
        raise ValueError("không phải ảnh hợp lệ")
    c.execute("INSERT INTO items(dataset_id, filename, path, size, width, height) VALUES(?,?,?,?,?,?)",
              (dataset_id, display_name, str(dest), size, w, h))


def ingest_images(dataset_id: str, filename: str, fileobj, result: Dict) -> None:
    ext = Path(filename).suffix.lower()
    with db() as c:
        if ext == ".zip":
            try:
                zf = zipfile.ZipFile(fileobj)
            except zipfile.BadZipFile:
                raise ValueError("file zip bị hỏng")
            total = 0
            for info in zf.infolist():
                e = Path(info.filename).suffix.lower()
                if info.is_dir() or "__MACOSX" in info.filename or e not in config.IMAGE_EXTS:
                    continue
                total += info.file_size
                if total > config.MAX_ZIP_UNCOMPRESSED:
                    raise ValueError("zip giải nén vượt giới hạn")
                try:
                    with zf.open(info) as src:
                        _add_image(c, dataset_id, src, safe_name(info.filename), e, config.MAX_IMAGE_BYTES)
                    result["added"] += 1
                except ValueError as ex:
                    result["skipped"] += 1
                    result["errors"].append(f"{info.filename}: {ex}")
        elif ext in config.IMAGE_EXTS:
            _add_image(c, dataset_id, fileobj, safe_name(filename), ext, config.MAX_IMAGE_BYTES)
            result["added"] += 1
        else:
            raise ValueError("định dạng không hỗ trợ (jpg, png, webp, bmp hoặc zip)")


def _pick_column(fields: List[str], wanted: Optional[str]) -> str:
    if wanted and wanted in fields:
        return wanted
    low = {f.lower().strip(): f for f in fields}
    for hint in config.TEXT_COLUMN_HINTS:
        if hint in low:
            return low[hint]
    return fields[0]


def _iter_text(filename: str, fileobj, column: Optional[str]):
    ext = Path(filename).suffix.lower()
    if ext == ".txt":
        for line in io.TextIOWrapper(fileobj, encoding="utf-8-sig", errors="replace"):
            yield line
    elif ext == ".csv":
        wrapper = io.TextIOWrapper(fileobj, encoding="utf-8-sig", errors="replace", newline="")
        head = wrapper.read(4096)
        wrapper.seek(0)
        try:
            dialect = csv.Sniffer().sniff(head, delimiters=",;\t|")
        except csv.Error:
            dialect = csv.excel
        reader = csv.DictReader(wrapper, dialect=dialect)
        if not reader.fieldnames:
            return
        col = _pick_column(reader.fieldnames, column)
        for row in reader:
            yield row.get(col)
    elif ext == ".jsonl":
        for line in io.TextIOWrapper(fileobj, encoding="utf-8-sig", errors="replace"):
            if line.strip():
                yield from _json_values(json.loads(line), column)
    elif ext == ".json":
        data = json.load(io.TextIOWrapper(fileobj, encoding="utf-8-sig", errors="replace"))
        yield from _json_values(data, column)
    else:
        raise ValueError("định dạng không hỗ trợ (txt, csv, json, jsonl)")


def _json_values(data, column: Optional[str]):
    if isinstance(data, dict):
        data = next((v for v in data.values() if isinstance(v, list)), [data])
    if not isinstance(data, list):
        data = [data]
    for el in data:
        if isinstance(el, str):
            yield el
        elif isinstance(el, dict):
            col = _pick_column(list(el.keys()), column) if el else None
            if col is not None and isinstance(el.get(col), str):
                yield el[col]


def ingest_text(dataset_id: str, filename: str, fileobj, column: Optional[str], result: Dict) -> None:
    # Giới hạn dung lượng: copy ra file tạm để vừa kiểm tra size vừa đọc lại được
    tmp = config.STORAGE / f"tmp_{uuid.uuid4().hex}"
    try:
        _copy_limited(fileobj, tmp, config.MAX_TEXT_FILE_BYTES)
        batch = []
        with db() as c, open(tmp, "rb") as f:
            def flush():
                c.executemany("INSERT INTO items(dataset_id, text, size) VALUES(?,?,?)", batch)
                result["added"] += len(batch)
                batch.clear()
            for t in _iter_text(filename, f, column):
                t = (t or "").strip()
                if not t:
                    result["skipped"] += 1
                    continue
                batch.append((dataset_id, t, len(t.encode("utf-8"))))
                if len(batch) >= 5000:
                    flush()
            flush()
    finally:
        tmp.unlink(missing_ok=True)


def remove_dataset_files(dataset_id: str, job_ids: List[str]) -> None:
    shutil.rmtree(config.UPLOADS / dataset_id, ignore_errors=True)
    shutil.rmtree(config.THUMBS / dataset_id, ignore_errors=True)
    for j in job_ids:
        shutil.rmtree(config.OUTPUTS / j, ignore_errors=True)
        (config.EXPORTS / f"{j}.zip").unlink(missing_ok=True)

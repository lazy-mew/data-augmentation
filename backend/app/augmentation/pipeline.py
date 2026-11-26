import unicodedata
from typing import Any, Dict, List, Tuple

from . import image_ops, text_ops  # noqa: F401  (đăng ký các augmenter)
from .base import Augmenter, clean_params, get_augmenter

Plan = List[Tuple[Augmenter, Dict[str, Any], float]]


def build_plan(media: str, cfg: Dict[str, Any]) -> Plan:
    plan: Plan = []
    for s in cfg["steps"]:
        aug = get_augmenter(s["name"], media)
        params = clean_params(aug, s.get("params") or {})
        params["_lang"] = cfg.get("lang", "auto")
        plan.append((aug, params, float(s.get("p", 1.0))))
    if not plan:
        raise ValueError("Cần chọn ít nhất 1 phương án tăng cường")
    return plan


def _apply(aug: Augmenter, x, params, rng):
    if isinstance(x, str):  # text: thử lại vài lần nếu kết quả không đổi
        for _ in range(3):
            y = aug.apply(x, params, rng)
            if y != x:
                return y
        return y
    return aug.apply(x, params, rng)


def generate(plan: Plan, cfg: Dict[str, Any], x, rng) -> List[Tuple[Any, List[str]]]:
    """Trả về list (kết quả, [tên các phép đã áp dụng])."""
    if isinstance(x, str):
        x = unicodedata.normalize("NFC", x)
    copies = int(cfg.get("copies", 1))
    out: List[Tuple[Any, List[str]]] = []
    if cfg.get("mode") == "separate":
        for aug, params, _p in plan:
            for _ in range(copies):
                out.append((_apply(aug, x, params, rng), [aug.name]))
        return out
    for _ in range(copies):
        y, applied = x, []
        for aug, params, p in plan:
            if rng.random() <= p:
                y = _apply(aug, y, params, rng)
                applied.append(aug.name)
        if not applied:  # luôn áp dụng ít nhất 1 phép
            aug, params, _p = rng.choice(plan)
            y = _apply(aug, y, params, rng)
            applied.append(aug.name)
        out.append((y, applied))
    return out

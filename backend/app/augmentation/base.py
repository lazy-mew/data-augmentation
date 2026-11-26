"""Registry/plugin: mỗi phép augmentation là 1 lớp Augmenter đăng ký vào REGISTRY.
Thêm phương án mới = thêm 1 lớp + @register; API và UI tự nhận (UI dựng form từ `params`)."""
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional


@dataclass
class Param:
    key: str
    label: str
    type: str  # float | int | bool | select
    default: Any
    min: Optional[float] = None
    max: Optional[float] = None
    step: Optional[float] = None
    options: Optional[List[str]] = None


class Augmenter:
    name = ""
    label = ""
    media = ""  # image | text
    description = ""
    params: List[Param] = []

    def apply(self, x, p: Dict[str, Any], rng):
        raise NotImplementedError

    def schema(self) -> dict:
        return {"name": self.name, "label": self.label, "media": self.media,
                "description": self.description, "params": [asdict(p) for p in self.params]}


REGISTRY: Dict[str, Augmenter] = {}


def register(cls):
    inst = cls()
    REGISTRY[inst.name] = inst
    return cls


def get_augmenter(name: str, media: str) -> Augmenter:
    aug = REGISTRY.get(name)
    if aug is None or aug.media != media:
        raise ValueError(f"Phương án '{name}' không tồn tại cho dữ liệu {media}")
    return aug


def clean_params(aug: Augmenter, raw: Dict[str, Any]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for p in aug.params:
        v = raw.get(p.key, p.default)
        try:
            if p.type == "bool":
                v = bool(v)
            elif p.type == "select":
                v = v if v in (p.options or []) else p.default
            else:
                v = float(v) if p.type == "float" else int(round(float(v)))
                if p.min is not None:
                    v = max(p.min, v)
                if p.max is not None:
                    v = min(p.max, v)
                if p.type == "int":
                    v = int(v)
        except (TypeError, ValueError):
            raise ValueError(f"Tham số '{p.key}' của '{aug.name}' không hợp lệ")
        out[p.key] = v
    return out

from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field


def ok(data: Any = None) -> dict:
    return {"data": data, "error": None}


class LoginIn(BaseModel):
    username: str
    password: str


class DatasetIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    type: Literal["image", "text"]


class Step(BaseModel):
    name: str
    params: Dict[str, Any] = {}
    p: float = Field(1.0, ge=0, le=1)  # xác suất áp dụng (chế độ chain)


class Pipeline(BaseModel):
    steps: List[Step] = Field(min_length=1, max_length=20)
    copies: int = Field(1, ge=1, le=20)
    mode: Literal["chain", "separate"] = "chain"
    include_original: bool = True
    seed: Optional[int] = None
    lang: Literal["auto", "en", "vi"] = "auto"


class JobIn(Pipeline):
    item_ids: Optional[List[int]] = None  # None = toàn bộ dataset


class PreviewIn(BaseModel):
    pipeline: Pipeline
    item_id: Optional[int] = None
    text: Optional[str] = None  # ghi đè nội dung mẫu (chỉ dataset text)

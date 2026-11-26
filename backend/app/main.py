from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from .core import config
from .db.database import init_db
from .routers import augment, auth, datasets, jobs

config.ensure_dirs()
init_db()

app = FastAPI(title="Data Augmentation API", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                   allow_methods=["*"], allow_headers=["*"])


def _err(status: int, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"data": None, "error": {"code": status, "message": message}})


@app.exception_handler(StarletteHTTPException)
async def http_exc(_: Request, exc: StarletteHTTPException):
    return _err(exc.status_code, str(exc.detail))


@app.exception_handler(RequestValidationError)
async def validation_exc(_: Request, exc: RequestValidationError):
    first = exc.errors()[0] if exc.errors() else {}
    loc = ".".join(str(x) for x in first.get("loc", []) if x not in ("body", "query"))
    return _err(422, f"Dữ liệu không hợp lệ: {loc} - {first.get('msg', '')}")


for r in (auth.router, datasets.router, augment.router, jobs.router):
    app.include_router(r)


@app.get("/api/health")
def health():
    return {"data": {"status": "ok"}, "error": None}


# Nếu đã build frontend (npm run build) thì phục vụ luôn từ backend -> chỉ cần chạy 1 lệnh
if config.FRONTEND_DIST.exists():
    app.mount("/", StaticFiles(directory=config.FRONTEND_DIST, html=True), name="frontend")

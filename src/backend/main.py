import os
import sys

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from src.backend.api import create_router
from src.backend.auth import SESSION_COOKIE, Auth, require_auth
from src.backend.db import Catalog, default_db_path
from src.backend.models import LoginRequest


def frontend_dist_path():
    """前端构建产物目录：源码运行时在 src/frontend/dist，打包后在 sys._MEIPASS/frontend。"""
    if getattr(sys, 'frozen', False) and hasattr(sys, '_MEIPASS'):
        return os.path.join(sys._MEIPASS, 'frontend')
    return os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'frontend', 'dist')


def create_app(db_type="sqlite", db_name=None, host="localhost", user="root", password=""):
    db_name = db_name or default_db_path()

    def catalog_factory():
        return Catalog.open(db_type, db_name, host=host, user=user, password=password)

    app = FastAPI(title="土味情话", docs_url="/api/docs", openapi_url="/api/openapi.json")
    auth = Auth()

    @app.get("/api/session")
    async def session(request: Request):
        return {"authenticated": auth.verify(request.cookies.get(SESSION_COOKIE))}

    @app.post("/api/login")
    async def login(body: LoginRequest, request: Request):
        if not auth.check_password(body.password):
            raise HTTPException(status_code=401, detail="密码错误")
        response = JSONResponse({"ok": True})
        response.set_cookie(
            SESSION_COOKIE,
            auth.make_token(),
            max_age=auth.ttl,
            httponly=True,
            samesite="lax",
            path="/",
            secure=request.headers.get("x-forwarded-proto") == "https",
        )
        return response

    @app.post("/api/logout")
    async def logout():
        response = JSONResponse({"ok": True})
        response.delete_cookie(SESSION_COOKIE, path="/")
        return response

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException):
        message = "not found" if exc.status_code == 404 else exc.detail
        return JSONResponse(status_code=exc.status_code, content={"error": message})

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        errors = exc.errors()
        message = errors[0].get("msg", "参数错误") if errors else "参数错误"
        return JSONResponse(status_code=400, content={"error": message})

    @app.exception_handler(Exception)
    async def server_error(request: Request, exc: Exception):
        return JSONResponse(status_code=500, content={"error": str(exc)})

    app.include_router(create_router(catalog_factory), dependencies=[Depends(require_auth(auth))])

    dist = frontend_dist_path()
    if os.path.isdir(dist):
        app.mount("/", StaticFiles(directory=dist, html=True), name="frontend")
    else:
        @app.get("/")
        def frontend_missing():
            return JSONResponse(
                status_code=503,
                content={"error": "前端尚未构建，请在 src/frontend 下执行 npm install && npm run build"},
            )

    return app


app = create_app()

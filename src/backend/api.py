from fastapi import APIRouter, HTTPException, Query

from src.backend.models import (
    MenuResponse,
    RandResponse,
    SearchResponse,
    TalkResponse,
)

MAX_LIMIT = 500


def create_router(catalog_factory):
    """catalog_factory() 返回一个带上下文管理器的 Catalog 实例。"""
    router = APIRouter(prefix="/api")

    @router.get("/menu", response_model=MenuResponse)
    def menu():
        with catalog_factory() as c:
            return {"categories": c.categories()}

    @router.get("/search", response_model=SearchResponse)
    def search(
        q: str = "",
        limit: int = Query(200, ge=1, le=MAX_LIMIT),
    ):
        with catalog_factory() as c:
            nothings, n_total = c.search_nothings(q, limit)
            talk, t_total = c.search_talk(q, limit)
        return {
            "nothings": nothings,
            "talk": talk,
            "nothings_total": n_total,
            "talk_total": t_total,
        }

    @router.get("/rand", response_model=RandResponse)
    def rand(count: int = Query(20, ge=1, le=MAX_LIMIT)):
        with catalog_factory() as c:
            return {"nothings": c.random_nothings(count)}

    @router.get("/talk", response_model=TalkResponse)
    def talk(
        category: str = "",
        limit: int = Query(200, ge=1, le=MAX_LIMIT),
    ):
        category = category.strip()
        if not category:
            raise HTTPException(status_code=400, detail="缺少 category 参数")
        with catalog_factory() as c:
            items, total = c.talk_by_category(category, limit)
        return {"talk": items, "total": total}

    return router

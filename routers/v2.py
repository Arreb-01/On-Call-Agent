"""Phase 2: 语义搜索路由。"""

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

router = APIRouter()
templates = Jinja2Templates(directory="templates")


@router.get("", response_class=HTMLResponse)
async def search_page(request: Request):
    return templates.TemplateResponse("v2.html", {"request": request})


@router.get("/search")
async def search(request: Request, q: str = ""):
    if not q:
        return {"query": q, "results": []}

    embedder = request.app.state.embedder
    index = request.app.state.embedding_index
    docs = request.app.state.sop_docs

    query_vec = embedder.encode(q)
    results = embedder.search(query_vec, index, docs)

    return {"query": q, "results": results}

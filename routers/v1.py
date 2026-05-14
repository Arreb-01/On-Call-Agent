"""Phase 1: 关键词搜索引擎路由。"""

import math

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

router = APIRouter()
templates = Jinja2Templates(directory="templates")


def _keyword_search(docs: dict, query: str, top_k: int = 10) -> list[dict]:
    """基于关键词的文档检索：大小写不敏感的子串匹配 + TF 排序。"""
    q_lower = query.lower()
    scored = []

    for doc_id, doc in docs.items():
        text_lower = doc["text"].lower()
        count = text_lower.count(q_lower)
        if count == 0:
            continue

        # TF score: 出现次数除以文档长度，再乘以 log(1 + count) 加权
        tf = count / len(doc["text"]) * math.log1p(count)
        score = round(min(tf * 100, 10.0), 4)

        # snippet: 关键词首次出现位置前后各 50 字
        pos = text_lower.find(q_lower)
        start = max(0, pos - 50)
        end = min(len(doc["text"]), pos + len(query) + 50)
        snippet = doc["text"][start:end]
        if start > 0:
            snippet = "..." + snippet
        if end < len(doc["text"]):
            snippet = snippet + "..."

        scored.append({
            "id": doc_id,
            "title": doc["title"],
            "snippet": snippet,
            "score": score,
        })

    scored.sort(key=lambda x: x["score"], reverse=True)
    return scored[:top_k]


@router.get("", response_class=HTMLResponse)
async def search_page(request: Request):
    return templates.TemplateResponse("v1.html", {"request": request})


@router.get("/search")
async def search(request: Request, q: str = ""):
    if not q:
        return {"query": q, "results": []}

    docs = request.app.state.sop_docs
    results = _keyword_search(docs, q)
    return {"query": q, "results": results}


@router.post("/documents", status_code=201)
async def upload_document(request: Request, payload: dict):
    docs = request.app.state.sop_docs
    doc_id = payload.get("id", "")
    html_content = payload.get("html", "")

    from services.parser import parse

    result = parse(html_content)
    docs[doc_id] = {
        "id": doc_id,
        "title": result["title"],
        "html": html_content,
        "text": result["text"],
    }
    return {"id": doc_id, "title": result["title"]}

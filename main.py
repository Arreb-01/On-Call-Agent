"""On-Call 助手 Web 应用入口。"""

import logging
from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

load_dotenv()

from routers import v1, v2, v3
from services import sop_loader
from services.embedder import Embedder

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 启动时加载 data/ 下所有 SOP 文件
    docs = sop_loader.load_all("data")
    app.state.sop_docs = docs
    logger.info("Loaded %d SOP documents: %s", len(docs), list(docs.keys()))

    # 预计算 embedding 索引
    embedder = Embedder()
    app.state.embedder = embedder
    app.state.embedding_index = embedder.build_index(docs)
    logger.info("Embedding index built.")

    yield
    # 清理（无需操作）


app = FastAPI(title="On-Call Assistant", lifespan=lifespan)

app.mount("/static", StaticFiles(directory="static"), name="static")

app.include_router(v1.router, prefix="/v1", tags=["v1"])
app.include_router(v2.router, prefix="/v2", tags=["v2"])
app.include_router(v3.router, prefix="/v3", tags=["v3"])


@app.get("/sop/{doc_id}", response_class=HTMLResponse)
async def sop_page(doc_id: str):
    docs = app.state.sop_docs
    if doc_id not in docs:
        return HTMLResponse("<h1>文档不存在</h1>", status_code=404)
    return HTMLResponse(content=docs[doc_id]["html"])

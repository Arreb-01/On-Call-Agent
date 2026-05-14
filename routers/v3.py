"""Phase 3: On-Call Agent 对话路由。"""

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.templating import Jinja2Templates

from services.agent import run_agent

router = APIRouter()
templates = Jinja2Templates(directory="templates")


@router.get("", response_class=HTMLResponse)
async def chat_page(request: Request):
    return templates.TemplateResponse("v3.html", {"request": request})


@router.post("/chat")
async def chat(request: Request):
    body = await request.json()
    messages = body.get("messages", [])

    async def event_stream():
        async for event in run_agent(messages):
            yield event

    return StreamingResponse(event_stream(), media_type="text/event-stream")

"""On-Call Agent 服务：基于 Kimi API 的 agentic loop，支持 readFile 工具和 SSE 流式输出。"""

import json
import logging
import os

from openai import OpenAI

logger = logging.getLogger(__name__)

_SENTINEL = object()

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
MAX_TOOL_ROUNDS = 10
MAX_FILE_SIZE = 50 * 1024

SYSTEM_PROMPT = """你是公司的 On-Call 智能助手。data/ 目录下有 100 份 On-Call SOP 文档，文件名格式为 sop-001.html 到 sop-100.html。

已知文档主题索引（用于辅助你定位文件，但内容仍需通过 readFile 读取）：
- sop-001: 后端服务（OOM、服务超时、降级、故障分级）
- sop-002: 数据库DBA（主从延迟、慢查询、连接池、数据恢复）
- sop-003: 前端（白屏、CDN 加载失败、兼容性、性能劣化）
- sop-004: SRE（K8s 集群、监控告警、容量规划）
- sop-005: 信息安全（事件分级、入侵检测、漏洞响应）
- sop-006: 数据平台（数据管道、ETL、Spark 集群）
- sop-007: 移动客户端（崩溃率、热修复、推送）
- sop-008: AI 算法（推理延迟、推荐质量、GPU 集群）
- sop-009: QA（测试环境、自动化测试、发版卡点）
- sop-010: 网络 & CDN（CDN 节点、DNS、DDoS）

工作流程：
1. 根据用户问题判断相关的 SOP 文档
2. 调用 readFile 读取相关文档（可读多个）
3. 基于文档内容给出结构化的处理建议：故障定位 → 处理步骤 → 升级时机 → 禁止操作
4. 如果一次读取的文档信息不够，继续读其他相关文档
5. 所有建议必须有 SOP 出处，不要凭空发挥"""

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "readFile",
            "description": "读取 data/ 目录下的 SOP 文件内容（HTML 格式）。文件名必须精确，不支持通配符或列目录。",
            "parameters": {
                "type": "object",
                "properties": {
                    "fname": {
                        "type": "string",
                        "description": "文件名，如 sop-001.html",
                    }
                },
                "required": ["fname"],
            },
        },
    }
]


def safe_read_file(fname: str) -> str:
    """安全读取 data/ 目录下的文件，防止路径穿越。"""
    if any(c in fname for c in ("/", "\\", "..", "\0")) or os.path.isabs(fname):
        return "ERROR: invalid filename"
    fpath = os.path.realpath(os.path.join(DATA_DIR, fname))
    if not fpath.startswith(os.path.realpath(DATA_DIR) + os.sep) and fpath != os.path.realpath(DATA_DIR):
        return "ERROR: path traversal denied"
    if not os.path.isfile(fpath):
        return "ERROR: file not found"
    with open(fpath, "r", encoding="utf-8") as f:
        content = f.read()
    if len(content) > MAX_FILE_SIZE:
        content = content[:MAX_FILE_SIZE] + "\n[...truncated due to size...]"
    return content


def run_agent_sync(messages: list):
    """同步 agentic loop 生成器，yield SSE 格式的事件字符串。"""
    api_key = os.environ.get("MOONSHOT_API_KEY", "")
    if not api_key:
        yield f"data: {json.dumps({'type': 'text', 'content': '错误：未配置 MOONSHOT_API_KEY 环境变量。请在 .env 文件中设置。'}, ensure_ascii=False)}\n\n"
        yield f"data: {json.dumps({'type': 'done'})}\n\n"
        return

    client = OpenAI(api_key=api_key, base_url="https://api.moonshot.cn/v1")
    all_messages = [{"role": "system", "content": SYSTEM_PROMPT}] + messages

    for _ in range(MAX_TOOL_ROUNDS):
        try:
            stream = client.chat.completions.create(
                model="kimi-k2.5",
                messages=all_messages,
                tools=TOOLS,
                tool_choice="auto",
                stream=True,
            )
        except Exception as e:
            yield f"data: {json.dumps({'type': 'text', 'content': f'API 调用失败：{e}'}, ensure_ascii=False)}\n\n"
            yield f"data: {json.dumps({'type': 'done'})}\n\n"
            return

        content_parts = []
        reasoning_parts = []
        tool_calls_accum: dict[int, dict] = {}
        finish_reason = None

        for chunk in stream:
            choice = chunk.choices[0]
            delta = choice.delta
            finish_reason = choice.finish_reason

            if delta.content:
                content_parts.append(delta.content)
                yield f"data: {json.dumps({'type': 'text', 'content': delta.content}, ensure_ascii=False)}\n\n"

            if hasattr(delta, 'reasoning_content') and delta.reasoning_content:
                reasoning_parts.append(delta.reasoning_content)

            if delta.tool_calls:
                for tc in delta.tool_calls:
                    idx = tc.index
                    if idx not in tool_calls_accum:
                        tool_calls_accum[idx] = {"id": "", "name": "", "arguments": ""}
                    if tc.id:
                        tool_calls_accum[idx]["id"] = tc.id
                    if tc.function:
                        if tc.function.name:
                            tool_calls_accum[idx]["name"] = tc.function.name
                        if tc.function.arguments:
                            tool_calls_accum[idx]["arguments"] += tc.function.arguments

        # 构建 assistant 消息
        assistant_msg: dict = {"role": "assistant"}
        if content_parts:
            assistant_msg["content"] = "".join(content_parts)
        if reasoning_parts:
            assistant_msg["reasoning_content"] = "".join(reasoning_parts)
        if tool_calls_accum:
            assistant_msg["tool_calls"] = []
            assistant_msg["content"] = assistant_msg.get("content") or None
            for _, v in sorted(tool_calls_accum.items()):
                assistant_msg["tool_calls"].append(
                    {
                        "id": v["id"],
                        "type": "function",
                        "function": {
                            "name": v["name"],
                            "arguments": v["arguments"],
                        },
                    }
                )
        all_messages.append(assistant_msg)

        if finish_reason != "tool_calls":
            break

        # 执行工具调用
        for _, tc in sorted(tool_calls_accum.items()):
            args = json.loads(tc["arguments"])
            fname = args["fname"]
            result = safe_read_file(fname)

            yield f"data: {json.dumps({'type': 'tool_call', 'id': tc['id'], 'name': 'readFile', 'input': {'fname': fname}}, ensure_ascii=False)}\n\n"
            yield f"data: {json.dumps({'type': 'tool_result', 'id': tc['id'], 'fname': fname, 'preview': result[:200]}, ensure_ascii=False)}\n\n"

            all_messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tc["id"],
                    "content": result,
                }
            )

    yield f"data: {json.dumps({'type': 'done'})}\n\n"


async def run_agent(messages: list):
    """异步包装：将同步生成器转为异步迭代器。"""
    import asyncio

    gen = run_agent_sync(messages)

    def _next_item():
        try:
            return next(gen)
        except StopIteration:
            return _SENTINEL

    loop = asyncio.get_event_loop()
    while True:
        chunk = await loop.run_in_executor(None, _next_item)
        if chunk is _SENTINEL:
            break
        yield chunk

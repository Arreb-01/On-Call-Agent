# On-Call 助手

On-Call 智能助手，支持关键词搜索、语义搜索和 AI Agent 对话三种方式检索 SOP 文档。

## 技术栈

- 后端：Python 3.13 + FastAPI
- 前端：原生 HTML/JS/CSS
- Phase 1：子串匹配 + TF 排序
- Phase 2：sentence-transformers + BAAI/bge-small-zh-v1.5
- Phase 3：Kimi API (OpenAI 协议) + function calling

## 目录结构

```
question-1/
├── main.py              # FastAPI 入口
├── routers/
│   ├── v1.py            # 关键词搜索
│   ├── v2.py            # 语义搜索
│   └── v3.py            # Agent 对话
├── services/
│   ├── parser.py        # HTML 解析
│   ├── sop_loader.py    # SOP 文档加载
│   ├── embedder.py      # Embedding 服务
│   └── agent.py         # On-Call Agent
├── scripts/
│   └── test_all.py      # 自动化测试
├── templates/           # 页面模板
├── static/              # 前端资源
├── data/                # SOP 文档 (sop-001 ~ sop-010)
├── screenshot/          # 验收截图
├── .env.example
├── .gitignore
├── requirements.txt
└── README.md
```

## 设计思路

### Phase 1: 关键词搜索

用 parser 预处理后的纯文本做大小写不敏感搜索，评分公式 `count / doc_length * log(1 + count)`，归一化后排序。snippet 取关键词首次出现位置前后各 50 字。

### Phase 2: 语义搜索

用 bge-small-zh-v1.5 做中文语义向量（33M 参数，512 维）。长文档按 300 字符滑窗切分，50 字符重叠，chunk 前拼标题增强语义。启动时预计算 embedding，查询时余弦相似度排序，取每文档最大 chunk 得分。

### Phase 3: Agent 对话

走 Kimi API 的 function calling，实现了 `readFile` 工具。system prompt 里内置了 10 份文档的主题索引，模型能直接推断目标文件名，省去无效调用。最多 10 轮工具调用，流式 SSE 推送到前端。

## 快速启动

### 前置条件

- Python >= 3.11
- 网络（首次启动下载 embedding 模型约 100MB）

### 步骤

```bash
# 创建虚拟环境
python -m venv venv
# Windows:
venv\Scripts\activate
# Linux/macOS:
source venv/bin/activate

# 安装依赖
pip install -r requirements.txt

# 配置环境变量（Phase 3 需要）
cp .env.example .env
# 编辑 .env 填入 MOONSHOT_API_KEY
# 申请地址：https://platform.moonshot.cn

# 启动
uvicorn main:app --reload
```

启动后访问 http://localhost:8000/v1

### 运行测试

```bash
python scripts/test_all.py
```

## API

### Phase 1: 关键词搜索

| 方法 | 路径                   | 说明                                                  |
| ---- | ---------------------- | ----------------------------------------------------- |
| GET  | `/v1`                  | 搜索页面                                              |
| GET  | `/v1/search?q={query}` | 关键词搜索                                            |
| POST | `/v1/documents`        | 上传文档 `{"id":"sop-xxx","html":"<html>...</html>"}` |

搜索响应：
```json
{
  "query": "OOM",
  "results": [
    {"id": "sop-001", "title": "后端服务 On-Call SOP", "snippet": "...OutOfMemoryError...", "score": 0.15}
  ]
}
```

### Phase 2: 语义搜索

| 方法 | 路径                   | 说明     |
| ---- | ---------------------- | -------- |
| GET  | `/v2`                  | 搜索页面 |
| GET  | `/v2/search?q={query}` | 语义搜索 |

搜索响应：
```json
{
  "query": "黑客攻击",
  "results": [
    {"id": "sop-005", "title": "信息安全 On-Call SOP", "snippet": "...", "score": 0.58}
  ]
}
```

### Phase 3: Agent 对话

| 方法 | 路径       | 说明         |
| ---- | ---------- | ------------ |
| GET  | `/v3`      | 对话页面     |
| POST | `/v3/chat` | SSE 流式对话 |

请求体：
```json
{"messages": [{"role": "user", "content": "服务 OOM 了怎么办？"}]}
```

SSE 事件：
```
data: {"type": "text", "content": "..."}
data: {"type": "tool_call", "id": "call_xxx", "name": "readFile", "input": {"fname": "sop-001.html"}}
data: {"type": "tool_result", "id": "call_xxx", "fname": "sop-001.html", "preview": "前200字..."}
data: {"type": "done"}
```

curl 测试：
```bash
curl -N -X POST http://localhost:8000/v3/chat \
  -H "Content-Type: application/json" \
  -d '{"messages":[{"role":"user","content":"数据库主从延迟超过30秒怎么处理？"}]}'
```

## 环境变量

| 变量               | 说明         | 必需    |
| ------------------ | ------------ | ------- |
| `MOONSHOT_API_KEY` | Kimi API Key | Phase 3 |

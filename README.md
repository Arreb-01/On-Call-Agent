# On-Call 助手 Web 应用

公司 On-Call 智能助手，基于 FastAPI 构建。支持三种模式检索 10 份部门 SOP 文档：关键词搜索、语义搜索和 AI Agent 对话。

## 技术栈

- **后端**：Python 3.13 + FastAPI（异步）
- **前端**：原生 HTML + JS + CSS（无框架）
- **Phase 1**：纯文本子串匹配 + TF 排序
- **Phase 2**：sentence-transformers + BAAI/bge-small-zh-v1.5
- **Phase 3**：Kimi API (OpenAI 协议) + function calling

## 目录结构

```
question-1/
├── main.py              # FastAPI 入口，lifespan 加载文档和 embedding
├── routers/
│   ├── v1.py            # Phase 1: 关键词搜索
│   ├── v2.py            # Phase 2: 语义搜索
│   └── v3.py            # Phase 3: Agent 对话
├── services/
│   ├── parser.py        # HTML 解析（BeautifulSoup，去 script/style，解码实体）
│   ├── sop_loader.py    # 启动时加载 data/*.html
│   ├── embedder.py      # Embedding 服务（BGE-small-zh，分段编码，余弦相似度）
│   └── agent.py         # On-Call Agent（Kimi API + readFile 工具）
├── scripts/
│   └── test_all.py      # 自动化验收测试
├── templates/           # Jinja2 HTML 页面
│   ├── v1.html
│   ├── v2.html
│   └── v3.html
├── static/              # 前端静态资源
│   ├── style.css
│   ├── v1.js / v2.js / v3.js
├── data/                # SOP 文档（sop-001.html ~ sop-010.html）
├── screenshot/          # 验收截图
├── .env.example
├── .gitignore
├── requirements.txt
└── README.md
```

## 设计思路

### Phase 1: 关键词搜索

纯文本子串匹配，利用 parser 预处理后的纯文本做大小写不敏感搜索。评分使用 TF 公式：`count / doc_length * log(1 + count)`，归一化后排序。snippet 取关键词首次出现位置前后各 50 字。

**为什么不用 BM25**：文档数量少（10 份），TF 评分已足够区分相关性，无需 IDF。BM25 在文档集合较大时才有明显优势。

### Phase 2: 语义搜索

选用 BAAI/bge-small-zh-v1.5 模型（中文优化，33M 参数，embedding 维度 512）。长文档按 300 字符滑窗切分（50 字符重叠），每个 chunk 前拼接文档标题增强语义。启动时预计算所有 embedding，查询时用归一化向量的点积（等价余弦相似度）排序，取每文档最大 chunk 得分。

**为什么选 bge-small-zh**：MTEB 中文榜单表现优秀，模型体积小（~100MB），CPU 推理速度快，适合本项目的 10 份文档规模。

### Phase 3: Agent 对话

基于 Kimi API（兼容 OpenAI 协议），使用 function calling 实现 `readFile` 工具。System prompt 内置 10 份文档的主题索引，帮助模型快速定位文件。Agentic loop 最多 10 轮工具调用，流式输出通过 SSE 推送到前端。

**为什么用 system prompt 内置索引**：Agent 不能列目录或使用通配符，内置索引让模型能根据用户问题直接推断目标文件名，减少无效工具调用。

## 快速启动

### 前置条件

- Python >= 3.11
- 网络（首次启动需下载 ~100MB embedding 模型）

### 步骤

```bash
# 1. 创建并激活虚拟环境
python -m venv venv
# Windows:
venv\Scripts\activate
# Linux/macOS:
source venv/bin/activate

# 2. 安装依赖
pip install -r requirements.txt

# 3. 配置环境变量（Phase 3 需要）
cp .env.example .env
# 编辑 .env，填入 MOONSHOT_API_KEY
# 申请地址：https://platform.moonshot.cn

# 4. 启动
uvicorn main:app --reload
```

启动后访问 http://localhost:8000/v1

### 运行测试

```bash
python scripts/test_all.py
```

## API 文档

### Phase 1: 关键词搜索 `/v1`

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/v1` | 搜索页面 |
| GET | `/v1/search?q={query}` | 关键词搜索，返回匹配文档 |
| POST | `/v1/documents` | 上传文档 `{"id":"sop-xxx","html":"<html>...</html>"}` |

**GET /v1/search 响应：**
```json
{
  "query": "OOM",
  "results": [
    {"id": "sop-001", "title": "后端服务 On-Call SOP", "snippet": "...OutOfMemoryError...", "score": 0.15}
  ]
}
```

### Phase 2: 语义搜索 `/v2`

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/v2` | 搜索页面 |
| GET | `/v2/search?q={query}` | 语义搜索，返回相关性排序 |

**GET /v2/search 响应：**
```json
{
  "query": "黑客攻击",
  "results": [
    {"id": "sop-005", "title": "信息安全 On-Call SOP", "snippet": "...", "score": 0.58}
  ]
}
```

### Phase 3: Agent 对话 `/v3`

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/v3` | 对话页面（左对话 / 右工具面板） |
| POST | `/v3/chat` | Agent 对话，SSE 流式响应 |

**POST /v3/chat 请求体：**
```json
{"messages": [{"role": "user", "content": "服务 OOM 了怎么办？"}]}
```

**SSE 响应事件：**
```
data: {"type": "text", "content": "..."}           // 文本增量
data: {"type": "tool_call", "id": "call_xxx", "name": "readFile", "input": {"fname": "sop-001.html"}}
data: {"type": "tool_result", "id": "call_xxx", "fname": "sop-001.html", "preview": "前200字..."}
data: {"type": "done"}
```

**curl 测试：**
```bash
curl -N -X POST http://localhost:8000/v3/chat \
  -H "Content-Type: application/json" \
  -d '{"messages":[{"role":"user","content":"数据库主从延迟超过30秒怎么处理？"}]}'
```

## 环境变量

| 变量 | 说明 | 必需 |
|------|------|------|
| `MOONSHOT_API_KEY` | Kimi API Key | Phase 3 |

## 已知问题与优化方向

- **Phase 1**：当前为简单子串匹配，无法处理同义词（如"宕机"匹配不到"崩溃"）；可升级为 BM25 或加入同义词表
- **Phase 2**：embedding 模型在 CPU 上推理，首次加载较慢（~5s）；可换用更轻量模型或 GPU 加速
- **Phase 3**：Agent 依赖外部 API，无网络时不可用；可在本地部署开源 LLM 作为降级方案
- **通用**：前端为原生 JS，代码复用率低（v1.js 和 v2.js 高度重复）；可用轻量框架优化
- **通用**：对话历史仅保存在前端内存中，刷新即丢失；可加入后端 session 持久化

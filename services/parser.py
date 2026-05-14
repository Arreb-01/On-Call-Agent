"""HTML 文档解析模块：提取标题和正文纯文本。"""

import re

from bs4 import BeautifulSoup


def parse(html: str) -> dict:
    """解析 HTML 字符串，返回 {title, text}。

    - title: <title> 标签文本，HTML 实体已解码
    - text: 正文纯文本，已移除 script/style，HTML 实体已解码，连续空白已合并
    """
    soup = BeautifulSoup(html, "html.parser")

    # 移除 script 和 style 标签及其内容
    for tag in soup.find_all(["script", "style"]):
        tag.decompose()

    # 提取 title
    title_tag = soup.find("title")
    title = title_tag.get_text(strip=True) if title_tag else ""

    # 提取 body 文本（如果没有 body 标签，用整个 soup）
    body = soup.find("body")
    target = body if body else soup

    # 用空格分隔不同标签的文本
    text = target.get_text(separator=" ")

    # 合并连续空白为单个空格，并去除首尾空白
    text = re.sub(r"\s+", " ", text).strip()

    return {"title": title, "text": text}

"""SOP 文件加载器：启动时解析 data/*.html，提取标题和纯文本。"""

import glob
import os

from services.parser import parse


def load_all(data_dir: str) -> dict:
    """扫描 data_dir 下所有 sop-*.html，返回 {id: {id, title, html, text}}。"""
    docs: dict = {}
    pattern = os.path.join(data_dir, "sop-*.html")
    for filepath in sorted(glob.glob(pattern)):
        filename = os.path.basename(filepath)
        doc_id = os.path.splitext(filename)[0]  # e.g. "sop-001"

        with open(filepath, "r", encoding="utf-8") as f:
            html_content = f.read()

        result = parse(html_content)

        docs[doc_id] = {
            "id": doc_id,
            "title": result["title"],
            "html": html_content,
            "text": result["text"],
        }
    return docs

"""自动化测试脚本：覆盖三个阶段所有验收用例。"""

import sys
import os
import time
import warnings

warnings.filterwarnings("ignore")

# 确保项目根目录在 sys.path 中
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)


def test_phase1():
    """Phase 1: 关键词搜索验证。"""
    from services.sop_loader import load_all
    from routers.v1 import _keyword_search

    docs = load_all("data")
    results = []

    cases = [
        ("OOM", ["sop-001"], "sop-001 必须在结果中"),
        ("故障", None, "应返回多个文档"),
        ("replication", [], "应返回空（仅在 script 标签内）"),
        ("CDN", ["sop-003", "sop-010"], "sop-003 和 sop-010 必须在结果中"),
        ("&", None, "应返回包含 & 字符的文档"),
    ]

    for query, expected_ids, desc in cases:
        hits = _keyword_search(docs, query)
        hit_ids = [h["id"] for h in hits]

        if expected_ids == []:
            passed = len(hit_ids) == 0
        elif expected_ids is not None:
            passed = all(eid in hit_ids for eid in expected_ids)
        else:
            passed = len(hit_ids) > 0

        results.append({
            "phase": "Phase 1",
            "query": query,
            "desc": desc,
            "passed": passed,
            "detail": f"返回: {hit_ids[:5]}" if hit_ids else "返回: []",
        })

    return results


def test_phase2():
    """Phase 2: 语义搜索验证。"""
    from services.sop_loader import load_all
    from services.embedder import Embedder

    docs = load_all("data")
    embedder = Embedder()
    index = embedder.build_index(docs)

    cases = [
        ("服务器挂了", ["sop-001", "sop-004"], "sop-001 或 sop-004 在前 2"),
        ("黑客攻击", ["sop-005"], "sop-005 排第 1"),
        ("机器学习模型出问题", ["sop-008"], "sop-008 排第 1"),
        ("数据库慢", ["sop-002"], "sop-002 排第 1"),
        ("推送收不到", ["sop-007"], "sop-007 排第 1"),
    ]

    results = []
    for query, expected_ids, desc in cases:
        t0 = time.time()
        qvec = embedder.encode(query)
        hits = embedder.search(qvec, index, docs, top_k=3)
        elapsed = (time.time() - t0) * 1000
        hit_ids = [h["id"] for h in hits]

        primary = expected_ids[0]
        if len(expected_ids) > 1:
            passed = primary in hit_ids[:2]
        else:
            passed = hit_ids[0] == primary

        results.append({
            "phase": "Phase 2",
            "query": query,
            "desc": desc,
            "passed": passed,
            "detail": f"Top3: {hit_ids} ({elapsed:.0f}ms)",
        })

    return results


def test_phase3():
    """Phase 3: Agent 工具安全性验证（不调用 Kimi API）。"""
    from services.agent import safe_read_file

    results = []

    # 正常读取
    content = safe_read_file("sop-001.html")
    results.append({
        "phase": "Phase 3",
        "query": "readFile(sop-001.html)",
        "desc": "正常读取文件",
        "passed": len(content) > 100 and "<!DOCTYPE" in content,
        "detail": f"len={len(content)}",
    })

    # 文件不存在
    content = safe_read_file("sop-999.html")
    results.append({
        "phase": "Phase 3",
        "query": "readFile(sop-999.html)",
        "desc": "文件不存在返回错误",
        "passed": content == "ERROR: file not found",
        "detail": content,
    })

    # 路径穿越 ../
    content = safe_read_file("../main.py")
    results.append({
        "phase": "Phase 3",
        "query": "readFile(../main.py)",
        "desc": "拒绝路径穿越 ../",
        "passed": "ERROR" in content,
        "detail": content,
    })

    # 绝对路径
    content = safe_read_file("/etc/passwd")
    results.append({
        "phase": "Phase 3",
        "query": "readFile(/etc/passwd)",
        "desc": "拒绝绝对路径",
        "passed": "ERROR" in content,
        "detail": content,
    })

    # 反斜杠
    content = safe_read_file("..\\main.py")
    results.append({
        "phase": "Phase 3",
        "query": "readFile(..\\main.py)",
        "desc": "拒绝反斜杠路径",
        "passed": "ERROR" in content,
        "detail": content,
    })

    # 子目录
    content = safe_read_file("sub/dir/file.html")
    results.append({
        "phase": "Phase 3",
        "query": "readFile(sub/dir/file.html)",
        "desc": "拒绝子目录路径",
        "passed": "ERROR" in content,
        "detail": content,
    })

    return results


def main():
    print("=" * 70)
    print("  On-Call 助手 — 自动化验收测试")
    print("=" * 70)

    all_results = []

    print("\n>>> Phase 1: 关键词搜索")
    all_results.extend(test_phase1())

    print("\n>>> Phase 2: 语义搜索")
    all_results.extend(test_phase2())

    print("\n>>> Phase 3: Agent 安全性")
    all_results.extend(test_phase3())

    # 打印结果表格
    print("\n" + "=" * 70)
    print(f"{'Phase':<10} {'查询':<28} {'状态':<6} {'详情'}")
    print("-" * 70)
    for r in all_results:
        status = "PASS" if r["passed"] else "FAIL"
        print(f"{r['phase']:<10} {r['query']:<28} {status:<6} {r['detail']}")

    total = len(all_results)
    passed = sum(1 for r in all_results if r["passed"])
    print("-" * 70)
    print(f"总计: {passed}/{total} 通过")
    print("=" * 70)

    if passed < total:
        sys.exit(1)


if __name__ == "__main__":
    main()

# -*- coding: utf-8 -*-
"""语义索引构建与召回评估

用法：
    python -m semantic.evaluate                    # 用样本题库，建索引（有缓存则复用）+ 跑评估
    python -m semantic.evaluate --rebuild          # 强制重建
    python -m semantic.evaluate --bank 题库.json    # 用自己的题库评估
    python -m semantic.evaluate --cases 用例.json   # 用自己的用例评估（可选）

评估用例默认内置；题库默认 data/sample_bank.json（40 条样例题）。
样例题库仅用于验证链路，分数不代表真实题库效果。
"""
import argparse
import json
import os
import sys
import time

PROJECT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT)

from utils import QuestionMatcher
from semantic import Embedder, SemanticIndex, Retriever

DEFAULT_BANK = os.path.join(PROJECT, "data", "sample_bank.json")
MODEL_DIR = os.path.join(PROJECT, "models", "bge-small-zh-v1.5")
CACHE_DIR = os.path.join(PROJECT, ".cache", "semantic")
MAX_LEN = 128

# (查询, 期望命中的题目应包含的关键词；None 表示题库中没有该知识点)
CASES = [
    ("Vue3 响应式是怎么实现的", "Proxy"),
    ("组件之间怎么传值", "组件通信"),
    ("react hooks 有哪些", "Hooks"),
    ("js 判断数据类型的方法", "检查数据类型"),
    ("vue 的 diff 算法做了哪些优化", "diff"),
    ("为什么要用 nextTick", "nextTick"),
    ("说说 Promise 的三种状态", "Promise"),
    ("组件缓存是怎么做的", "keep-alive"),
    ("axios 拦截器怎么用", "Axios"),
    ("前端怎么实现深拷贝", "深拷贝"),
    ("B+ 树的底层结构", "B 树和 B+ 树"),
    ("RAG 的完整流程", "什么是 RAG"),
    ("向量数据库怎么选型", "什么是向量数据库"),
    ("chunk 大小怎么定", "文本分块"),
    ("怎么降低大模型幻觉", "幻觉"),
    ("Agent 的记忆怎么设计", "Agent 的记忆机制"),
    ("多智能体和单智能体有什么区别", "多智能体"),
    ("Function Calling 的完整流程", "Function Calling"),
    ("MCP 是什么", "MCP"),
    ("流式输出怎么实现", "流式"),
    ("OutputParser 有什么用", "输出解析器"),
    ("LangGraph 是什么", "什么是 LangGraph"),
    ("LangGraph 的 State 和 Node 是什么", "简述 LangGraph 中 State"),
    ("Temperature 怎么设置", "Temperature"),
    ("上下文窗口超了怎么办", "上下文窗口"),
    ("Rerank 重排是什么", "重排"),
    ("微调和 RAG 有什么区别", "微调"),
    ("提示词注入怎么防", "提示词注入"),
    ("RAG 检索时权限怎么控制", "RAG 检索时权限"),
    ("高并发怎么处理", "高并发和突发流量"),
    ("怎么保证数据一致性", "数据一致性"),
    ("知识库文档怎么更新", "知识库版本管理"),
    ("React 怎么优化性能", "React 中的性能优化"),
    ("多 Agent 怎么编排", "多 Agent 编排"),
    ("大模型输出 JSON 不稳定怎么办", "结构化数据"),
    ("RAG 检索不准怎么排查", "RAG召回"),
    ("Embedding 模型怎么选", "Embedding"),
    ("LangGraph 该不该用", "LangGraph 该不该用"),
    ("异步编程 asyncio 有什么坑", "asyncio"),
    ("MySQL 索引失效的场景", "索引失效"),
    # 负样本：题库中不存在
    ("Vue3 的 shallowRef 怎么用", None),
    ("React Server Components 原理", None),
    ("Kubernetes Pod 调度策略", None),
    ("Go 的 goroutine 调度", None),
    ("MySQL redo log 和 undo log 的区别", None),
    ("Redis RDB 和 AOF 持久化", None),
    ("Python GIL 是什么", None),
    ("CSS container query 怎么用", None),
    ("HTTP/3 的 QUIC 原理", None),
    ("JWT 的签名算法", None),
]


def build_or_load(bank, rebuild=False):
    with open(bank, "r", encoding="utf-8") as f:
        entries = json.load(f)
    emb = Embedder(MODEL_DIR, max_len=MAX_LEN)
    idx = SemanticIndex(emb, CACHE_DIR)
    key = SemanticIndex.make_key(SemanticIndex.file_key(bank), emb.model_id, emb.dim, MAX_LEN)

    if not rebuild and idx.is_fresh(key) and idx.load(key):
        print("[index] 命中缓存 %s，%d 条 / %d 行" % (key, len(idx.entries), len(idx.vectors)))
    else:
        t0 = time.time()
        rows = idx.build(entries)
        cost = time.time() - t0
        ok = idx.save(key)
        print("[index] 构建完成 %d 行 / %d 条，耗时 %.2fs，缓存写入=%s" % (rows, len(entries), cost, ok))
    return entries, emb, idx


def load_cases(path):
    """可选：从 JSON 文件加载自定义用例，格式为 [[查询, 期望关键词或 null], ...]"""
    if not path:
        return CASES
    with open(path, "r", encoding="utf-8") as f:
        raw = json.load(f)
    if not isinstance(raw, list):
        raise ValueError("用例文件应为二维数组: [[查询, 期望关键词或 null], ...]")
    out = []
    for item in raw:
        if isinstance(item, (list, tuple)) and len(item) == 2:
            out.append((str(item[0]), item[1]))
    if not out:
        raise ValueError("用例文件为空或格式不正确")
    return out


def main():
    parser = argparse.ArgumentParser(description="语义索引构建与召回评估")
    parser.add_argument("--bank", default=DEFAULT_BANK, help="题库 JSON 路径（默认 data/sample_bank.json）")
    parser.add_argument("--cases", default=None, help="自定义用例 JSON 路径（可选）")
    parser.add_argument("--rebuild", action="store_true", help="强制重建索引")
    args = parser.parse_args()

    if not os.path.exists(args.bank):
        parser.error("题库文件不存在: %s" % args.bank)
    if not os.path.isdir(MODEL_DIR) or not os.path.exists(os.path.join(MODEL_DIR, "model_int8.onnx")):
        parser.error(
            "未找到本地语义模型。请先运行 python scripts/download_model.py 下载模型，"
            "或将检索模式改为 fuzzy。"
        )

    cases = load_cases(args.cases)
    print("[config] 题库: %s" % args.bank)
    print("[config] 用例: %d 条正样本 + %d 条负样本" % (
        sum(1 for _, e in cases if e is not None),
        sum(1 for _, e in cases if e is None),
    ))

    entries, emb, idx = build_or_load(args.bank, args.rebuild)
    questions = [e["question"] for e in entries]
    answers = {e["question"]: e["answer"] for e in entries}
    matcher = QuestionMatcher(questions)

    retr = Retriever(
        index=idx, matcher=matcher, answers=answers, t_high=0.74, t_low=0.60, margin=0.13
    )

    pos_total = pos_hit = 0
    neg_total = neg_bad = 0
    rows = []

    for q, expect in cases:
        hits = idx.search(q, top_k=5)
        top1 = hits[0] if hits else None
        second = hits[1].score if len(hits) > 1 else 0.0
        margin = (top1.score - second) if top1 else 0.0
        r = retr.retrieve(q)

        if expect is None:
            neg_total += 1
            ok = not (top1 and top1.score >= 0.62)
            if not ok:
                neg_bad += 1
            rows.append((q, None, top1, top1.score if top1 else 0.0, margin, r.decision, ok))
        else:
            pos_total += 1
            ok = bool(top1 and expect in top1.question)
            if ok:
                pos_hit += 1
            rows.append((q, expect, top1, top1.score if top1 else 0.0, margin, r.decision, ok))

    print("\n%-42s %7s %7s %-8s %-6s %s" % ("查询", "top1分", "margin", "决策", "正确", "命中"))
    print("-" * 118)
    for q, expect, top1, score, margin, decision, ok in rows:
        flag = "OK" if ok else ("MISS" if expect else "误召")
        name = top1.question[:30] if top1 else "-"
        print("%-42s %7.3f %7.3f %-8s %-6s %s" % (q[:40], score, margin, decision, flag, name))

    print("\n正样本 top-1: %d/%d = %.1f%%" % (pos_hit, pos_total, 100.0 * pos_hit / pos_total))
    print("负样本误召(>=0.62): %d/%d = %.1f%%" % (neg_bad, neg_total, 100.0 * neg_bad / neg_total))

    # 分数分布，供阈值校准
    pos_scores = [r[3] for r in rows if r[1]]
    neg_scores = [r[3] for r in rows if r[1] is None]
    pos_scores.sort()
    print("\n正样本分数: min=%.3f p25=%.3f p50=%.3f p75=%.3f max=%.3f" % (
        pos_scores[0], pos_scores[len(pos_scores)//4], pos_scores[len(pos_scores)//2],
        pos_scores[len(pos_scores)*3//4], pos_scores[-1]))
    if neg_scores:
        print("负样本分数: max=%.3f 均值=%.3f" % (max(neg_scores), sum(neg_scores)/len(neg_scores)))

    decisions = {}
    for r in rows:
        decisions[r[5]] = decisions.get(r[5], 0) + 1
    print("决策分布:", decisions)


if __name__ == "__main__":
    main()

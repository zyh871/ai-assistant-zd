# -*- coding: utf-8 -*-
"""检索编排与分档决策

decision:
- answer  : 高置信，直接返回题库答案
- confirm : 中置信，返回候选让用户选
- miss    : 未命中
"""
import logging
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


@dataclass
class RetrievalResult:
    decision: str
    hit: object = None
    candidates: list = field(default_factory=list)
    margin: float = 0.0
    reason: str = ""


class Retriever:
    def __init__(
        self,
        index=None,
        matcher=None,
        answers=None,
        t_high=0.80,
        t_low=0.62,
        margin=0.05,
        top_k=5,
        mode="semantic",
        hybrid=False,
        alpha=0.65,
    ):
        self.index = index
        self.matcher = matcher
        self.answers = answers or {}
        self.t_high = t_high
        self.t_low = t_low
        self.margin_min = margin
        self.top_k = top_k
        self.mode = mode
        self.hybrid = hybrid
        self.alpha = alpha

    # ------------------------------------------------------------ 精确/兜底
    def _exact(self, text):
        if not self.matcher:
            return None, 0.0
        q, score = self.matcher.match(text)
        if q and score >= 0.999:
            return q, score
        return None, 0.0

    def _fuzzy(self, text):
        if not self.matcher:
            return None, 0.0
        return self.matcher.match(text)

    # ------------------------------------------------------------ 主入口
    def retrieve(self, text):
        text = str(text or "").strip()
        if not text:
            return RetrievalResult("miss", reason="空输入")

        # L0 精确匹配
        q, score = self._exact(text)
        if q:
            ans = self.answers.get(q, "")
            if str(ans).strip():
                from .index import Hit

                hit = Hit(question=q, answer=ans, score=1.0, entry_index=-1, source="exact")
                return RetrievalResult("answer", hit=hit, margin=1.0, reason="精确命中")

        # 语义索引不可用 → 旧的字面匹配
        if self.mode != "semantic" or not (self.index and self.index.ready):
            q, score = self._fuzzy(text)
            if q and str(self.answers.get(q, "")).strip():
                from .index import Hit

                hit = Hit(
                    question=q,
                    answer=self.answers[q],
                    score=score,
                    entry_index=-1,
                    source="fuzzy",
                )
                return RetrievalResult("answer", hit=hit, margin=score, reason="字面匹配兜底")
            return RetrievalResult("miss", reason="语义索引不可用且字面未命中")

        # L1 语义召回
        hits = self.index.search(
            text, top_k=self.top_k, hybrid=self.hybrid, alpha=self.alpha
        )
        if not hits:
            return RetrievalResult("miss", reason="语义召回为空")

        top1 = hits[0]
        second = hits[1].score if len(hits) > 1 else 0.0
        margin = top1.score - second

        # L2 分档
        if top1.score >= self.t_high and margin >= self.margin_min:
            return RetrievalResult("answer", hit=top1, margin=margin, reason="高置信")
        if top1.score >= self.t_low:
            # 保留全部 top-k：正确答案有时排在 4~5 位（如「Vue3 响应式」
            # 的 Proxy 题排第 5），按阈值过滤会把正确答案一起滤掉。
            return RetrievalResult(
                "confirm", hit=top1, candidates=hits, margin=margin, reason="中置信，需确认"
            )
        return RetrievalResult(
            "miss",
            hit=top1,
            candidates=hits,
            margin=margin,
            reason="低于阈值 (%.3f < %.2f)" % (top1.score, self.t_low),
        )

    # ------------------------------------------------------------ 便捷方法
    def answer_text(self, text):
        """直接返回要输出的文本；不需要输出时返回 None"""
        r = self.retrieve(text)
        if r.decision == "answer" and r.hit and str(r.hit.answer).strip():
            return r.hit.answer
        return None

# -*- coding: utf-8 -*-
"""轻量 BM25（零依赖）

分词策略：英文/数字按词，中文按单字 + 相邻双字（bigram）。
不引入 jieba，避免新依赖；对短题目这种规模足够。
"""
import math
import re
from collections import Counter

from utils import normalize_text

_EN = re.compile(r"[a-z][a-z0-9_+#.\-]*")
_ZH = re.compile(r"[\u4e00-\u9fff]")


def tokenize(text):
    t = normalize_text(text)
    toks = _EN.findall(t)
    zh = _ZH.findall(t)
    toks.extend(zh)
    toks.extend(zh[i] + zh[i + 1] for i in range(len(zh) - 1))
    return toks


class BM25:
    def __init__(self, docs, k1=1.5, b=0.75):
        self.k1 = k1
        self.b = b
        self.docs = [Counter(tokenize(d)) for d in docs]
        self.lens = [sum(c.values()) for c in self.docs]
        self.N = len(self.docs)
        self.avgdl = (sum(self.lens) / self.N) if self.N else 0.0

        df = Counter()
        for c in self.docs:
            df.update(c.keys())
        self.idf = {
            t: math.log(1.0 + (self.N - d + 0.5) / (d + 0.5)) for t, d in df.items()
        }

    def scores(self, query):
        """返回每个文档的 BM25 分（未归一化）"""
        out = [0.0] * self.N
        if not self.N or not self.avgdl:
            return out
        for t in tokenize(query):
            idf = self.idf.get(t)
            if not idf:
                continue
            for i, c in enumerate(self.docs):
                f = c.get(t, 0)
                if not f:
                    continue
                dl = self.lens[i]
                denom = f + self.k1 * (1 - self.b + self.b * dl / self.avgdl)
                out[i] += idf * f * (self.k1 + 1) / denom
        return out

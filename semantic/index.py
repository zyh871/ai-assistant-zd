# -*- coding: utf-8 -*-
"""语义索引：构建、缓存、检索

多向量策略：每条题目的主问法 + 全部 aliases 都编码成独立行，
检索命中任意行后聚合回条目，取该条目的最高分。

混合检索：向量分与 BM25 分（各自按条目聚合）做加权融合。
BM25 负责兜住专有名词（Proxy、nextTick、B+树），向量负责语义泛化。
"""
import hashlib
import json
import logging
import os
import time
from dataclasses import dataclass, field

import numpy as np

from .bm25 import BM25

logger = logging.getLogger(__name__)


@dataclass
class Hit:
    question: str
    answer: str
    score: float
    entry_index: int
    source: str = "semantic"
    tags: list = field(default_factory=list)


class SemanticIndex:
    def __init__(self, embedder, cache_dir):
        self.embedder = embedder
        self.cache_dir = cache_dir
        self.entries = []
        self.rows = []
        self.vectors = None          # (rows, dim) float32, 已归一化
        self.row_entry = None        # (rows,) int32 -> entries 下标
        self.bm25 = None

    # ------------------------------------------------------------ 构建
    def build(self, entries, progress=None):
        rows, row_entry = [], []
        for i, e in enumerate(entries):
            q = str(e.get("question", "")).strip()
            if not q:
                continue
            rows.append(q)
            row_entry.append(i)
            seen = {q}
            for a in e.get("aliases") or []:
                a = str(a).strip()
                if a and a not in seen:
                    rows.append(a)
                    row_entry.append(i)
                    seen.add(a)

        if not rows:
            self.entries, self.rows, self.vectors, self.row_entry = [], [], None, None
            self.bm25 = None
            return 0

        t0 = time.time()
        vecs = self.embedder.encode(rows, batch_size=32)
        self.entries = list(entries)
        self.rows = rows
        self.vectors = np.ascontiguousarray(vecs, dtype=np.float32)
        self.row_entry = np.asarray(row_entry, dtype=np.int32)
        self.bm25 = BM25(rows)
        logger.info(
            "索引构建完成: %d 条题目 / %d 行向量，耗时 %.2fs",
            len(entries), len(rows), time.time() - t0,
        )
        if progress:
            progress(len(rows))
        return len(rows)

    @property
    def ready(self):
        return self.vectors is not None and len(self.entries) > 0

    # ------------------------------------------------------------ 缓存
    @staticmethod
    def make_key(*parts):
        h = hashlib.sha256()
        for p in parts:
            h.update(str(p).encode("utf-8", "ignore"))
            h.update(b"\x00")
        return h.hexdigest()[:16]

    @staticmethod
    def file_key(path):
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        return h.hexdigest()

    def _dir(self, key):
        return os.path.join(self.cache_dir, key)

    def save(self, key):
        if not self.ready:
            return False
        d = self._dir(key)
        os.makedirs(d, exist_ok=True)
        vpath = os.path.join(d, "vectors.npy")
        mpath = os.path.join(d, "meta.json")
        tmp_v = vpath + ".tmp"
        tmp_m = mpath + ".tmp"
        try:
            with open(tmp_v, "wb") as f:
                np.save(f, self.vectors)
            meta = {
                "model_id": self.embedder.model_id,
                "dim": int(self.vectors.shape[1]),
                "rows": int(self.vectors.shape[0]),
                "built_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                "row_entry": self.row_entry.tolist(),
                "rows_text": self.rows,
                "entries": self.entries,
            }
            with open(tmp_m, "w", encoding="utf-8") as f:
                json.dump(meta, f, ensure_ascii=False)
            os.replace(tmp_v, vpath)
            os.replace(tmp_m, mpath)
            return True
        except Exception as e:
            logger.error("索引保存失败: %s", e)
            return False

    def load(self, key):
        d = self._dir(key)
        vpath = os.path.join(d, "vectors.npy")
        mpath = os.path.join(d, "meta.json")
        if not (os.path.exists(vpath) and os.path.exists(mpath)):
            return False
        try:
            with open(mpath, "r", encoding="utf-8") as f:
                meta = json.load(f)
            if meta.get("model_id") != self.embedder.model_id:
                logger.info("索引模型不匹配，忽略缓存")
                return False
            if int(meta.get("dim", -1)) != self.embedder.dim:
                return False
            vecs = np.load(vpath)
            if vecs.ndim != 2 or vecs.shape[1] != self.embedder.dim:
                return False
            entries = meta.get("entries") or []
            row_entry = meta.get("row_entry") or []
            rows_text = meta.get("rows_text") or []
            if vecs.shape[0] != len(row_entry) or len(row_entry) == 0:
                logger.info("索引元数据不一致，忽略缓存")
                return False
            if len(rows_text) != len(row_entry):
                # 旧版缓存没有 rows_text，BM25 无法对齐，必须重建
                logger.info("缓存缺少 rows_text，忽略缓存")
                return False
            self.entries = entries
            self.vectors = np.ascontiguousarray(vecs, dtype=np.float32)
            self.row_entry = np.asarray(row_entry, dtype=np.int32)
            # BM25 不落盘，加载时重建（313 行约数毫秒）
            self.rows = rows_text
            self.bm25 = BM25(self.rows)
            return True
        except Exception as e:
            logger.warning("索引加载失败，将重建: %s", e)
            return False

    def is_fresh(self, key):
        d = self._dir(key)
        return os.path.exists(os.path.join(d, "vectors.npy")) and os.path.exists(
            os.path.join(d, "meta.json")
        )

    # ------------------------------------------------------------ 检索
    def _aggregate(self, values):
        """把行级分数聚合到条目级（取最大值）"""
        best = {}
        for r, s in enumerate(values):
            e = int(self.row_entry[r])
            s = float(s)
            if s > best.get(e, -2.0):
                best[e] = s
        return best

    def search(self, query, top_k=5, is_query=True, hybrid=False, alpha=0.65, pool=20):
        if not self.ready:
            return []
        qv = self.embedder.encode([query], is_query=is_query)[0]
        vec = self._aggregate(self.vectors @ qv)

        if hybrid and self.bm25 is not None:
            # BM25 只在向量候选池内重排，不引入新条目。
            # 若允许 BM25 扩展候选，弱字面重合的噪声条目会被抬高。
            pool_ids = {
                e for e, _ in sorted(vec.items(), key=lambda kv: -kv[1])[:pool]
            }
            bm_all = self._aggregate(self.bm25.scores(query))
            bm_pool = {e: bm_all.get(e, 0.0) for e in pool_ids}
            maxb = max(bm_pool.values()) if bm_pool else 0.0
            final = {}
            for e in pool_ids:
                b = (bm_pool[e] / maxb) if maxb > 0 else 0.0
                final[e] = alpha * vec[e] + (1 - alpha) * b
        else:
            final = vec

        ranked = sorted(final.items(), key=lambda kv: -kv[1])[:top_k]
        hits = []
        for e, s in ranked:
            item = self.entries[e]
            hits.append(
                Hit(
                    question=item.get("question", ""),
                    answer=item.get("answer", ""),
                    score=s,
                    entry_index=e,
                    tags=item.get("tags") or [],
                )
            )
        return hits

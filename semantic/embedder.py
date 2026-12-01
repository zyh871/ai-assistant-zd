# -*- coding: utf-8 -*-
"""ONNX Embedding 封装（BGE-small-zh-v1.5）

要点：
- 用 onnxruntime + tokenizers，不依赖 torch / transformers
- BGE 使用 CLS token pooling（不是 mean pooling）
- 输出统一 L2 归一化，点积即余弦相似度
- 中文词表对英文术语不友好，强制 lowercase 以走 WordPiece 子词拆分
"""
import json
import logging
import os

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer
from tokenizers.normalizers import BertNormalizer

logger = logging.getLogger(__name__)

QUERY_PREFIX = "为这个句子生成表示以用于检索相关文章："
_CANDIDATES = ("model_int8.onnx", "model_quantized.onnx", "model.onnx")


class Embedder:
    def __init__(self, model_dir, max_len=128, use_query_prefix=True, threads=None):
        # 前缀只作用于查询侧，文档侧不加。
        # A/B 实测（本机 40 条改述）：top-1 从 85% 提升到 92.5%，默认开启。
        self.model_dir = model_dir
        self.max_len = max_len
        self.use_query_prefix = use_query_prefix
        self._session = None
        self._tokenizer = None
        self._input_names = set()
        self._dim = 0
        self._onnx_path = ""
        self._load(threads)

    # ---------------------------------------------------------------- 加载
    def _find_onnx(self):
        for name in _CANDIDATES:
            p = os.path.join(self.model_dir, name)
            if os.path.exists(p):
                return p
        return ""

    def _load(self, threads):
        self._onnx_path = self._find_onnx()
        if not self._onnx_path:
            raise FileNotFoundError(
                "未在 %s 找到 ONNX 模型（期望 %s）" % (self.model_dir, "/".join(_CANDIDATES))
            )
        tok_path = os.path.join(self.model_dir, "tokenizer.json")
        if not os.path.exists(tok_path):
            raise FileNotFoundError("缺少 tokenizer.json: %s" % tok_path)

        so = ort.SessionOptions()
        so.intra_op_num_threads = threads or max(1, min(4, os.cpu_count() or 1))
        so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        self._session = ort.InferenceSession(
            self._onnx_path, so, providers=["CPUExecutionProvider"]
        )
        self._input_names = {i.name for i in self._session.get_inputs()}
        self._dim = int(self._session.get_outputs()[0].shape[-1])

        self._tokenizer = Tokenizer.from_file(tok_path)
        # 中文 BERT 词表不含 Vue3/React 这类词，必须小写后走 WordPiece 子词
        self._tokenizer.normalizer = BertNormalizer(
            clean_text=True, handle_chinese_chars=True, lowercase=True
        )
        self._tokenizer.enable_truncation(max_length=self.max_len)
        self._tokenizer.enable_padding(pad_id=0, pad_token="[PAD]")

        logger.info(
            "Embedder 就绪: %s dim=%d max_len=%d",
            os.path.basename(self._onnx_path), self._dim, self.max_len,
        )

    # ---------------------------------------------------------------- 属性
    @property
    def available(self):
        return self._session is not None and self._tokenizer is not None

    @property
    def dim(self):
        return self._dim

    @property
    def model_id(self):
        try:
            st = os.stat(self._onnx_path)
            return "%s:%d:%d" % (os.path.basename(self._onnx_path), st.st_size, int(st.st_mtime))
        except OSError:
            return os.path.basename(self._onnx_path)

    # ---------------------------------------------------------------- 编码
    def _run(self, batch):
        encs = self._tokenizer.encode_batch(batch)
        ids = np.array([e.ids for e in encs], dtype=np.int64)
        mask = np.array([e.attention_mask for e in encs], dtype=np.int64)
        feeds = {"input_ids": ids, "attention_mask": mask}
        if "token_type_ids" in self._input_names:
            feeds["token_type_ids"] = np.zeros_like(ids)
        out = self._session.run(None, feeds)[0]
        # BGE: CLS pooling
        vec = out[:, 0, :].astype(np.float32)
        norm = np.linalg.norm(vec, axis=1, keepdims=True)
        norm[norm == 0] = 1.0
        return vec / norm

    def encode(self, texts, batch_size=32, is_query=False):
        """返回 shape=(N, dim) 的 float32 已归一化向量"""
        if not isinstance(texts, (list, tuple)):
            texts = [texts]
        texts = [str(t or "") for t in texts]
        if not texts:
            return np.zeros((0, self._dim), dtype=np.float32)

        prefix = QUERY_PREFIX if (is_query and self.use_query_prefix) else ""
        work = [(prefix + t) if prefix else t for t in texts]

        out = []
        for i in range(0, len(work), batch_size):
            out.append(self._run(work[i: i + batch_size]))
        return np.vstack(out)

    def similarity(self, a, b):
        v = self.encode([a, b])
        return float(v[0] @ v[1])


def load_config(model_dir):
    p = os.path.join(model_dir, "config.json")
    if not os.path.exists(p):
        return {}
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)

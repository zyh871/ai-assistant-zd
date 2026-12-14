import threading
import time
import random
import logging
import os
import json
from unicode_input import send_unicode_char
import pyperclip
from config import config
from document_parser import DocumentParserManager
from utils import QuestionMatcher
from ai_service import ModelScopeAI, SYSTEM_PROMPT

logger = logging.getLogger(__name__)

VALID_PROVIDERS = {"ollama", "modelscope"}


class AutoAnswerCore:
    def __init__(self):
        self.questions = []
        self.answers = {}
        self.current_question = None
        self.matcher = QuestionMatcher([])
        self.error_callback = None
        self.confirm_callback = None
        self.typing_speed = 0.05
        self.typing_random_pause = False
        self.auto_enter_on_symbol = True

        self.parser_manager = DocumentParserManager()
        self.ai_service = ModelScopeAI()
        self.ollama_client = None
        self.input_handler = None
        self._active_provider = "ollama"

        # 语义召回（未加载题库或索引未就绪时为 None，自动走原有字面匹配）
        self.retriever = None
        self._aliases = {}
        self._index_thread = None

        self._load_config()
        self._init_ollama()

    def _load_config(self):
        typing_cfg = config.get("typing", {})
        self.typing_speed = typing_cfg.get("speed", 0.05)
        self.typing_random_pause = typing_cfg.get("random_pause", False)

        saved_provider = config.get("active_provider", "ollama")
        if saved_provider in VALID_PROVIDERS:
            self._active_provider = saved_provider
        else:
            self._active_provider = "ollama"
            config.set("active_provider", "ollama")
            config.save()

        ai_cfg = config.get("ai", {})
        if ai_cfg.get("enabled", False):
            api_key = ai_cfg.get("api_key")
            model = ai_cfg.get("model", "Qwen/Qwen3.5-35B-A3B")
            timeout = ai_cfg.get("timeout", 30)
            max_retries = ai_cfg.get("max_retries", 3)
            retry_delay = ai_cfg.get("retry_delay", 2)
            self.ai_service.initialize(api_key, model, timeout, max_retries, retry_delay)

    def _init_ollama(self):
        ollama_cfg = config.get("ollama", {})
        should_init = ollama_cfg.get("enabled", False) or self._active_provider == "ollama"
        if should_init:
            model_dir = ollama_cfg.get("model_directory", "")
            host = ollama_cfg.get("host", "127.0.0.1")
            port = ollama_cfg.get("port", 11434)
            timeout = ollama_cfg.get("timeout", 60)
            try:
                from ollama_api import OllamaClient
                self.ollama_client = OllamaClient(
                    host=host, port=port,
                    timeout=timeout,
                    model_directory=model_dir if model_dir else None
                )
                active_model = ollama_cfg.get("active_model", "")
                if active_model:
                    try:
                        self.ollama_client.load_model(active_model)
                    except Exception:
                        pass
            except Exception as e:
                logger.error(f"Ollama 初始化失败: {e}")
                self.ollama_client = None

    def get_active_provider(self):
        return self._active_provider

    def get_provider_display_name(self, provider=None):
        p = provider or self._active_provider
        if p == "ollama":
            model_name = ""
            if self.ollama_client:
                model_name = self.ollama_client.get_active_model() or ""
            return f"本地模型 (Ollama{f': {model_name}' if model_name else ''})"
        elif p == "modelscope":
            model_name = self.ai_service.model if self.ai_service.is_ready() else ""
            return f"云端API (ModelScope{f': {model_name}' if model_name else ''})"
        return p

    def switch_provider(self, provider):
        if provider not in VALID_PROVIDERS:
            return False, f"无效的提供者: {provider}，可选值: {VALID_PROVIDERS}"

        prev = self._active_provider
        self._active_provider = provider

        if provider == "ollama" and self.ollama_client is None:
            self._ensure_ollama_client()

        config.set("active_provider", provider)
        config.save()
        return True, f"已从 {self.get_provider_display_name(prev)} 切换到 {self.get_provider_display_name(provider)}"

    def _ensure_ollama_client(self):
        """确保 Ollama 客户端已初始化"""
        if self.ollama_client is not None:
            return True
        try:
            ollama_cfg = config.get("ollama", {})
            model_dir = ollama_cfg.get("model_directory", "")
            host = ollama_cfg.get("host", "127.0.0.1")
            port = ollama_cfg.get("port", 11434)
            timeout = ollama_cfg.get("timeout", 60)
            from ollama_api import OllamaClient
            self.ollama_client = OllamaClient(
                host=host, port=port,
                timeout=timeout,
                model_directory=model_dir if model_dir else None
            )
            active_model = ollama_cfg.get("active_model", "")
            if active_model:
                try:
                    self.ollama_client.load_model(active_model)
                except Exception:
                    pass
            return True
        except Exception as e:
            logger.error(f"Ollama 动态初始化失败: {e}")
            return False

    def load_document(self, file_path):
        questions, answers = self.parser_manager.parse(file_path)
        self.questions = questions
        self.answers = answers
        self.matcher = QuestionMatcher(questions)
        self.current_question = self.questions[0] if self.questions else None
        missing = [q for q in self.questions if not str(self.answers.get(q, '')).strip()]
        if missing:
            logger.warning(f"题库中有 {len(missing)} 道题缺少答案，命中时会回退到 AI 生成")
        logger.info(f"题库加载完成: {len(self.questions)} 道题")
        # 语义索引在后台构建，未就绪时检索自动回退到字面匹配
        self._aliases = self._load_aliases(file_path)
        self._start_index_build(file_path)
        return len(questions)

    # ---------------------------------------------------------- 语义召回
    @staticmethod
    def _load_aliases(file_path):
        """从 JSON 题库额外读取 aliases（解析器只取 question/answer）"""
        if not str(file_path).lower().endswith(".json"):
            return {}
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            return {}
        if not isinstance(data, list):
            return {}
        out = {}
        for item in data:
            if not isinstance(item, dict):
                continue
            q = item.get("question", item.get("问题", ""))
            if isinstance(q, str) and q.strip() and item.get("aliases"):
                out[q.strip()] = [str(a) for a in item["aliases"] if str(a).strip()]
        return out

    def _retrieval_cfg(self, key, default=None):
        return config.get("retrieval." + key, default)

    def _start_index_build(self, file_path):
        """后台构建语义索引，失败不影响主流程"""
        if self._retrieval_cfg("mode", "semantic") != "semantic":
            logger.info("retrieval.mode=fuzzy，跳过语义索引")
            return

        entries = []
        for q in self.questions:
            e = {"question": q, "answer": self.answers.get(q, "")}
            aliases = self._aliases.get(q)
            if aliases:
                e["aliases"] = aliases
            entries.append(e)

        def build():
            try:
                from semantic import Embedder, SemanticIndex, Retriever
                from utils import QuestionMatcher

                base = os.path.dirname(os.path.abspath(__file__))
                model_dir = self._retrieval_cfg(
                    "model_dir", os.path.join("models", "bge-small-zh-v1.5")
                )
                if not os.path.isabs(model_dir):
                    model_dir = os.path.join(base, model_dir)
                cache_dir = self._retrieval_cfg("cache_dir", os.path.join(".cache", "semantic"))
                if not os.path.isabs(cache_dir):
                    cache_dir = os.path.join(base, cache_dir)
                if not os.path.exists(model_dir) or not os.path.exists(
                    os.path.join(model_dir, "model_int8.onnx")
                ):
                    logger.warning(
                        "语义模型缺失，回退字面匹配。请运行: python scripts/download_model.py "
                        "下载模型，或在 config.json 将 retrieval.mode 设为 fuzzy。"
                    )
                    return

                max_len = int(self._retrieval_cfg("max_len", 128))
                emb = Embedder(model_dir, max_len=max_len)
                idx = SemanticIndex(emb, cache_dir)
                key = SemanticIndex.make_key(
                    SemanticIndex.file_key(file_path), emb.model_id, emb.dim, max_len
                )
                if not (idx.is_fresh(key) and idx.load(key)):
                    idx.build(entries)
                    idx.save(key)

                self.retriever = Retriever(
                    index=idx,
                    matcher=self.matcher,
                    answers=self.answers,
                    t_high=float(self._retrieval_cfg("t_high", 0.74)),
                    t_low=float(self._retrieval_cfg("t_low", 0.60)),
                    margin=float(self._retrieval_cfg("margin", 0.13)),
                    top_k=int(self._retrieval_cfg("top_k", 5)),
                    mode="semantic",
                    hybrid=bool(self._retrieval_cfg("hybrid", False)),
                    alpha=float(self._retrieval_cfg("alpha", 0.65)),
                )
                logger.info("语义检索就绪: %d 条 / %d 行向量", len(idx.entries), len(idx.vectors))
            except Exception as e:
                logger.warning("语义索引构建失败，回退字面匹配: %s", e, exc_info=True)
                self.retriever = None

        t = threading.Thread(target=build, daemon=True)
        self._index_thread = t
        t.start()

    def get_supported_formats(self):
        return self.parser_manager.get_supported_formats()

    def set_error_callback(self, callback):
        """注册错误回调，用于把后台线程里的失败反馈给界面层"""
        self.error_callback = callback

    def set_confirm_callback(self, callback):
        """注册候选确认回调。语义检索为中置信时调用，由界面层展示候选列表。"""
        self.confirm_callback = callback

    def _report_error(self, message):
        logger.error(f"[答题助手] {message}")
        callback = self.error_callback
        if callback is None:
            return
        try:
            callback(message)
        except Exception:
            logger.exception("错误回调执行失败")

    def set_current_question(self, question):
        if question in self.answers:
            self.current_question = question
            return True
        return False

    def _type_answer(self, answer):
        if not isinstance(answer, str) or not answer:
            logger.warning(f"待输出内容为空或非字符串，已跳过输出: {answer!r}")
            return
        for ch in answer:
            delay = self.typing_speed
            if self.typing_random_pause:
                delay = self.typing_speed * (0.5 + random.random())
                if random.random() < 0.05:
                    delay += 0.3
            time.sleep(delay)
            send_unicode_char(ch, auto_enter=self.auto_enter_on_symbol)

    def output_answer(self, question=None):
        """输出题库答案。question 为空时沿用 current_question。

        只有真正取到非空答案并启动输出线程才返回 True。
        旧实现在取不到答案时会退回 current_question，导致把上一题的答案打出去。
        """
        target = self.current_question if question is None else question
        if not target:
            logger.warning("未指定题目，跳过题库输出")
            return False
        if target not in self.answers:
            logger.warning(f"题库中不存在该题目的答案，跳过题库输出: {target!r}")
            return False
        answer = self.answers[target]
        if not isinstance(answer, str) or not answer.strip():
            logger.warning(f"题目答案为空，跳过题库输出: {target!r}")
            return False
        self.current_question = target
        threading.Thread(target=self._type_answer, args=(answer,), daemon=True).start()
        return True

    def output_text(self, answer, question=None):
        """直接输出一段答案文本（语义检索命中时走这里）"""
        if not isinstance(answer, str) or not answer.strip():
            logger.warning("待输出文本为空，已跳过输出")
            return False
        if question:
            self.current_question = question
        threading.Thread(target=self._type_answer, args=(answer,), daemon=True).start()
        return True

    def _generate_via_ollama(self, question):
        if not self.ollama_client:
            self._ensure_ollama_client()
        if not self.ollama_client:
            raise RuntimeError("Ollama 服务未初始化，请在设置中启用 Ollama 并选择本地模型")
        if not self.ollama_client.get_active_model():
            raise RuntimeError("未加载本地模型，请在 Ollama 面板中选择并加载模型")
        try:
            response = self.ollama_client.generate(
                prompt=question,
                system=SYSTEM_PROMPT,
                options={"temperature": 0.2},
                think=False,
            )
            return response.get("response", "")
        except Exception as e:
            error_msg = str(e)
            if "Connection error" in error_msg or "连接失败" in error_msg:
                raise RuntimeError("无法连接到 Ollama 服务。请确保 Ollama 服务已启动 (运行 ollama serve)，且模型已加载") from e
            raise RuntimeError(f"Ollama 推理失败: {error_msg}") from e

    def _generate_via_modelscope(self, question):
        if not self.ai_service.is_ready():
            raise RuntimeError("ModelScope 服务未启用或未就绪")
        try:
            return self.ai_service.generate_answer(question)
        except Exception as e:
            raise RuntimeError(f"ModelScope 推理失败: {e}") from e

    def _generate_answer(self, question):
        """尝试使用当前提供者生成答案，失败时自动回退到备用提供者"""
        provider = self._active_provider
        if provider == "ollama":
            try:
                return self._generate_via_ollama(question)
            except RuntimeError as e:
                logger.warning(f"[Ollama 失败，尝试回退] {e}")
                if self.ai_service.is_ready():
                    return self._generate_via_modelscope(question)
                raise
        elif provider == "modelscope":
            try:
                return self._generate_via_modelscope(question)
            except RuntimeError as e:
                logger.warning(f"[ModelScope 失败，尝试回退] {e}")
                if self.ollama_client and self.ollama_client.get_active_model():
                    return self._generate_via_ollama(question)
                raise
        raise RuntimeError(f"未知的提供者: {provider}")

    def output_ai_answer(self, question):
        logger.info("[AI 生成] 开始，提供者=%s", self._active_provider)
        # 预先检查是否至少有一个提供者可用
        ollama_ok = bool(self.ollama_client and self.ollama_client.get_active_model())
        modelscope_ok = self.ai_service.is_ready()
        if not ollama_ok and not modelscope_ok:
            # 尝试动态初始化 Ollama
            if self._ensure_ollama_client() and self.ollama_client \
                    and self.ollama_client.get_active_model():
                ollama_ok = True
        if not ollama_ok and not modelscope_ok:
            self._report_error(
                "未匹配到题目，且没有可用的 AI 提供者（Ollama 未加载模型 / ModelScope 未就绪）"
            )
            return False

        def generate_and_type():
            try:
                answer = self._generate_answer(question)
            except Exception as e:
                self._report_error(f"AI 生成答案失败: {e}")
                return
            if not answer or not str(answer).strip():
                self._report_error("AI 返回了空答案")
                return
            logger.info("[AI 生成] 完成，答案字符数=%d", len(str(answer).strip()))
            self._type_answer(str(answer))

        threading.Thread(target=generate_and_type, daemon=True).start()
        return True

    def output_answer_from_clipboard(self):
        """答题分发主入口：先匹配题库，命中则输出题库答案，否则按开关回退到 AI。"""
        try:
            clipboard_text = pyperclip.paste().strip()
        except Exception as e:
            self._report_error(f"读取剪贴板失败: {e}")
            return False

        if not clipboard_text:
            logger.info("剪贴板为空，跳过本次触发")
            return False

        # L1 语义检索优先；索引未就绪时 retriever 为 None，自动走原有字面匹配
        skip_fuzzy = False
        retriever = self.retriever
        if retriever is not None:
            result = retriever.retrieve(clipboard_text)
            logger.info(
                "[语义检索] decision=%s score=%.3f margin=%.3f reason=%s",
                result.decision,
                result.hit.score if result.hit else 0.0,
                result.margin,
                result.reason,
            )
            if result.decision == "answer" and result.hit:
                if self.output_text(result.hit.answer, result.hit.question):
                    return True
            elif result.decision == "confirm":
                skip_fuzzy = True
                if config.get("knowledge_base.fallback_to_ai", False):
                    logger.info("[语义检索] 结果不确定，按 AI 兜底设置调用模型")
                else:
                    logger.info(
                        "[中置信候选] %s",
                        [h.question for h in (result.candidates or [])[:3]],
                    )
                    cb = self.confirm_callback
                    if cb is not None:
                        try:
                            cb(result.candidates or [], clipboard_text)
                        except Exception:
                            logger.exception("候选确认回调执行失败")
                        return False

        if not skip_fuzzy:
            best, score = self.matcher.match(clipboard_text)
            if best:
                logger.info(f"[题库命中] 相似度={score:.3f} 题目={best!r}")
                if self.output_answer(best):
                    return True
                # 命中但答案缺失或为空，继续走 AI 兜底
                logger.warning(f"[题库命中但无可用答案] 转入 AI 兜底: {best!r}")
            else:
                logger.info(f"[题库未命中] 剪贴板内容={clipboard_text[:60]!r}")

        if not config.get("knowledge_base.fallback_to_ai", False):
            logger.info("knowledge_base.fallback_to_ai 为 false，未命中即结束")
            return False

        return self.output_ai_answer(clipboard_text)

    def get_ai_status(self):
        status = self.ai_service.get_status()
        status["active_provider"] = self._active_provider
        status["provider_display"] = self.get_provider_display_name()
        ollama_info = self.get_ollama_status()
        if ollama_info.get("active_model"):
            status["ollama"] = ollama_info
        return status

    def get_ollama_status(self):
        if not self.ollama_client:
            self._ensure_ollama_client()
        if not self.ollama_client:
            return {"enabled": False, "status": "未初始化"}
        status = self.ollama_client.get_status()
        return {
            "enabled": True,
            "status": "就绪",
            "active_model": status.get("active_model"),
            "model_directory": status.get("model_directory"),
            "available_models_count": status.get("available_models_count", 0),
            "version": status.get("version"),
        }

    def switch_ollama_model(self, model_name, unload_previous=True):
        if not self.ollama_client:
            self._ensure_ollama_client()
        if not self.ollama_client:
            return False, "Ollama 未初始化"
        try:
            result = self.ollama_client.switch_model(model_name, unload_previous)
            config.set("ollama.active_model", model_name)
            config.save()
            return True, result
        except Exception as e:
            return False, str(e)

    def load_ollama_model(self, model_name):
        if not self.ollama_client:
            self._ensure_ollama_client()
        if not self.ollama_client:
            return False, "Ollama 未初始化"
        try:
            self.ollama_client.load_model(model_name)
            config.set("ollama.active_model", model_name)
            config.save()
            return True, f"模型 {model_name} 加载成功"
        except Exception as e:
            return False, str(e)

    def unload_ollama_model(self, model_name):
        if not self.ollama_client:
            self._ensure_ollama_client()
        if not self.ollama_client:
            return False, "Ollama 未初始化"
        try:
            self.ollama_client.unload_model(model_name)
            if config.get("ollama.active_model") == model_name:
                config.set("ollama.active_model", "")
                config.save()
            return True, f"模型 {model_name} 卸载成功"
        except Exception as e:
            return False, str(e)

    def list_ollama_models(self):
        if not self.ollama_client:
            self._ensure_ollama_client()
        if not self.ollama_client:
            return []
        try:
            return self.ollama_client.list_models()
        except Exception:
            return []

    def test_ai_connection(self):
        if self._active_provider == "ollama":
            return self.test_ollama_connection()
        return self.ai_service.is_ready()

    def test_ollama_connection(self):
        if not self.ollama_client:
            self._ensure_ollama_client()
        if not self.ollama_client:
            return False
        try:
            return self.ollama_client.is_service_available()
        except Exception:
            return False

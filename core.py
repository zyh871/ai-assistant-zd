import threading
import time
import random
import logging
from unicode_input import send_unicode_char
import pyperclip
from config import config
from document_parser import DocumentParserManager
from utils import match_question
from ai_service import ModelScopeAI

logger = logging.getLogger(__name__)

VALID_PROVIDERS = {"ollama", "modelscope"}

SYSTEM_PROMPT = "你是答题助手。用正式、书面、简洁的语言直接回答问题，答案控制在三句话以内。禁止使用任何格式符号（包括星号、井号、列表符、序号、括号、引号等），禁止换行，只输出纯文字答案。"


class AutoAnswerCore:
    def __init__(self):
        self.questions = []
        self.answers = {}
        self.current_question = None
        self.typing_speed = 0.05
        self.typing_random_pause = False
        self.auto_enter_on_symbol = True

        self.parser_manager = DocumentParserManager()
        self.ai_service = ModelScopeAI()
        self.ollama_client = None
        self.input_handler = None
        self._active_provider = "ollama"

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
        if self.questions:
            self.current_question = self.questions[0]
        return len(questions)

    def get_supported_formats(self):
        return self.parser_manager.get_supported_formats()

    def set_current_question(self, question):
        if question in self.answers:
            self.current_question = question
            return True
        return False

    def _type_answer(self, answer):
        for ch in answer:
            delay = self.typing_speed
            if self.typing_random_pause:
                delay = self.typing_speed * (0.5 + random.random())
                if random.random() < 0.05:
                    delay += 0.3
            time.sleep(delay)
            send_unicode_char(ch, auto_enter=self.auto_enter_on_symbol)

    def output_answer(self):
        if self.current_question and self.current_question in self.answers:
            answer = self.answers[self.current_question]
            threading.Thread(target=self._type_answer, args=(answer,), daemon=True).start()
            return True
        return False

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
        # 预先检查是否至少有一个提供者可用
        ollama_ok = bool(self.ollama_client and self.ollama_client.get_active_model())
        modelscope_ok = self.ai_service.is_ready()
        if not ollama_ok and not modelscope_ok:
            # 尝试动态初始化 Ollama
            if self._ensure_ollama_client() and self.ollama_client.get_active_model():
                ollama_ok = True
        if not ollama_ok and not modelscope_ok:
            return False

        def generate_and_type():
            try:
                answer = self._generate_answer(question)
                if answer:
                    self._type_answer(answer)
            except RuntimeError as e:
                logger.error(f"[AI 输出错误] {e}")

        threading.Thread(target=generate_and_type, daemon=True).start()
        return True

    def output_ollama_answer(self, question):
        if not self.ollama_client:
            self._ensure_ollama_client()
        if not self.ollama_client or not self.ollama_client.get_active_model():
            return False

        def generate_and_type():
            try:
                answer = self._generate_via_ollama(question)
                if answer:
                    self._type_answer(answer)
            except RuntimeError as e:
                logger.error(f"[Ollama 输出错误] {e}")

        threading.Thread(target=generate_and_type, daemon=True).start()
        return True

    def output_answer_from_clipboard(self):
        clipboard_text = pyperclip.paste().strip()
        if not clipboard_text:
            return False

        best, ratio = match_question(clipboard_text, self.questions)
        if best:
            self.set_current_question(best)
            self.output_answer()
            return True

        fallback_to_ai = config.get("knowledge_base.fallback_to_ai", False)
        if fallback_to_ai:
            return self.output_ai_answer(clipboard_text)

        return False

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

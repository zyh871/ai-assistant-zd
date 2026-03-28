import threading
import time
import pyautogui
import random
from unicode_input import send_unicode_char   # 直接发送单个字符
import pyperclip
from config import config
from ai_service import LocalAI
from document_parser import DocumentParserManager
from utils import match_question
from unicode_input import type_unicode_string

class AutoAnswerCore:
    def __init__(self):
        self.questions = []          # 题目列表
        self.answers = {}             # 题目 -> 答案文本
        self.current_question = None  # 当前选中的题目
        self.typing_speed = 0.05          # 默认打字速度（秒/字）
        self.typing_random_pause = False  # 是否随机卡顿

        # 核心组件
        self.parser_manager = DocumentParserManager()
        self.ai_service = LocalAI()
        self.input_handler = None     # 将在GUI中初始化

        # 加载配置
        self._load_config()

    def _load_config(self):
        """从配置加载AI设置"""
        ai_cfg = config.get("ai", {})
        if ai_cfg.get("provider") == "ollama":
            ollama_cfg = ai_cfg.get("ollama", {})
            self.ai_service.initialize(
                "ollama",
                base_url=ollama_cfg.get("base_url", "http://localhost:11434"),
                model=ollama_cfg.get("model", "qwen3:4b"),
                temperature=ollama_cfg.get("temperature", 0.1)
            )
        # 读取打字设置
        typing_cfg = config.get("typing", {})
        self.typing_speed = typing_cfg.get("speed", 0.05)
        self.typing_random_pause = typing_cfg.get("random_pause", False)

    def load_document(self, file_path):
        """加载文档题库"""
        questions, answers = self.parser_manager.parse(file_path)
        self.questions = questions
        self.answers = answers
        if self.questions:
            self.current_question = self.questions[0]
        return len(questions)

    def get_supported_formats(self):
        """获取支持的文档格式"""
        return self.parser_manager.get_supported_formats()

    def set_current_question(self, question):
        """设置当前题目"""
        if question in self.answers:
            self.current_question = question
            return True
        return False

    def _type_answer(self, answer):
        """模拟人工打字，支持速度和随机卡顿"""
        for ch in answer:
        # 计算本次延迟
            delay = self.typing_speed
            if self.typing_random_pause:
            # 随机波动 ±50%
                delay = self.typing_speed * (0.5 + random.random())
                # 5% 概率额外增加一个长停顿（0.3秒）
                if random.random() < 0.05:
                    delay += 0.3
            time.sleep(delay)
            send_unicode_char(ch)

    def output_answer(self):
        """输出当前题目的答案"""
        if self.current_question and self.current_question in self.answers:
            answer = self.answers[self.current_question]
            threading.Thread(target=self._type_answer, args=(answer,), daemon=True).start()
            return True
        return False

    def output_ai_answer(self, question=None, context=""):
        if not self.ai_service.is_ready():
            return False
        if question is None:
            question = self.current_question
        if question:
            try:
                answer = self.ai_service.generate_answer(question, context)
                threading.Thread(target=self._type_answer, args=(answer,), daemon=True).start()
                return True
            except Exception as e:
                print(f"AI生成失败: {e}")
                return False
        return False

    def output_answer_from_clipboard(self):
        """核心方法：从剪贴板匹配题目并输出答案（支持AI回退）"""
        clipboard_text = pyperclip.paste().strip()
        if not clipboard_text:
            return False

        # 模糊匹配
        best, ratio = match_question(clipboard_text, self.questions)
        if best:
            self.set_current_question(best)
            self.output_answer()
            return True
        else:
            # 未匹配，检查是否启用AI回退
            fallback_to_ai = config.get("knowledge_base.fallback_to_ai", True)
            if fallback_to_ai and self.ai_service.is_ready():
                self.output_ai_answer(question=clipboard_text, context=clipboard_text)
                return True
        return False

    def get_ai_status(self):
        """获取AI服务状态"""
        return self.ai_service.get_status()

    def test_ai_connection(self):
        """测试AI连接"""
        return self.ai_service.is_ready()
    

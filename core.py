import threading
import time
import pyautogui
import random
from unicode_input import send_unicode_char   # 直接发送单个字符
import pyperclip
from config import config
from document_parser import DocumentParserManager
from utils import match_question
from unicode_input import type_unicode_string
from ai_service import ModelScopeAI

class AutoAnswerCore:
    def __init__(self):
        self.questions = []          # 题目列表
        self.answers = {}             # 题目 -> 答案文本
        self.current_question = None  # 当前选中的题目
        self.typing_speed = 0.05          # 默认打字速度（秒/字）
        self.typing_random_pause = False  # 是否随机卡顿
        self.auto_enter_on_symbol = True   # 是否在遇到特定符号时自动触发Enter

        # 核心组件
        self.parser_manager = DocumentParserManager()
        self.ai_service = ModelScopeAI()
        self.input_handler = None     # 将在GUI中初始化

        # 加载配置
        self._load_config()

    def _load_config(self):
        """从配置加载设置"""
        typing_cfg = config.get("typing", {})
        self.typing_speed = typing_cfg.get("speed", 0.05)
        self.typing_random_pause = typing_cfg.get("random_pause", False)

        ai_cfg = config.get("ai", {})
        if ai_cfg.get("enabled", False):
            api_key = ai_cfg.get("api_key")
            model = ai_cfg.get("model", "Qwen/Qwen3.5-35B-A3B")
            timeout = ai_cfg.get("timeout", 30)
            max_retries = ai_cfg.get("max_retries", 3)
            retry_delay = ai_cfg.get("retry_delay", 2)
            self.ai_service.initialize(api_key, model, timeout, max_retries, retry_delay)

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
        """模拟人工打字，支持速度和随机卡顿，在遇到特定符号时自动触发Enter"""
        for ch in answer:
            delay = self.typing_speed
            if self.typing_random_pause:
                delay = self.typing_speed * (0.5 + random.random())
                if random.random() < 0.05:
                    delay += 0.3
            time.sleep(delay)
            
            send_unicode_char(ch, auto_enter=self.auto_enter_on_symbol)

    def output_answer(self):
        """输出当前题目的答案"""
        if self.current_question and self.current_question in self.answers:
            answer = self.answers[self.current_question]
            threading.Thread(target=self._type_answer, args=(answer,), daemon=True).start()
            return True
        return False

    def output_ai_answer(self, question):
        """使用AI生成答案并输出"""
        if not self.ai_service.is_ready():
            return False
        
        def generate_and_type():
            answer = self.ai_service.generate_answer(question)
            self._type_answer(answer)
        
        threading.Thread(target=generate_and_type, daemon=True).start()
        return True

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
            # 未匹配到，检查是否启用AI回退
            fallback_to_ai = config.get("knowledge_base.fallback_to_ai", False)
            if fallback_to_ai and self.ai_service.is_ready():
                return self.output_ai_answer(clipboard_text)
        
        return False

    def get_ai_status(self):
        """获取AI服务状态"""
        return self.ai_service.get_status()

    def test_ai_connection(self):
        """测试AI连接"""
        return self.ai_service.is_ready()

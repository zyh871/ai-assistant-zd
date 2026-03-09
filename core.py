import threading
import time
import random
import pyautogui
from config import config
from ai_service import LocalAI
from document_parser import DocumentParserManager
from input_handler import InputHandlerManager
import pyperclip
from utils import match_question

class AutoAnswerCore:
    def __init__(self):
        self.questions = []          # 题目列表
        self.answers = {}             # 题目 -> 答案文本
        self.current_question = None  # 当前选中的题目
        self.listening = False        # 是否正在监听
        self.mouse_listener = None

        # 新增组件
        self.parser_manager = DocumentParserManager()
        self.ai_service = LocalAI()
        self.input_handler = InputHandlerManager()

        # 剪切板监听相关（支持多回调）
        self.clipboard_content = ""
        self.clipboard_listener = None
        self.clipboard_monitoring = False
        self.clipboard_callbacks = []  # 存储多个回调函数

        # 慢速输出相关
        self.typing_thread = None
        self.is_typing = False
        self.typing_target_window = None
        self.typing_target_word = False

        # 初始化配置
        self._load_config()

    def _load_config(self):
        """从配置加载设置（AI等）"""
        # AI设置
        ai_cfg = config.get("ai", {})
        if ai_cfg.get("provider") == "ollama":
            ollama_cfg = ai_cfg.get("ollama", {})
            self.ai_service.initialize(
                "ollama",
                base_url=ollama_cfg.get("base_url", "http://localhost:11434"),
                model=ollama_cfg.get("model", "llama2"),
                temperature=ollama_cfg.get("temperature", 0.1)
            )

    def load_docx(self, file_path):
        """加载 Word 题库 (兼容旧接口)"""
        self.load_document(file_path)

    def load_document(self, file_path):
        """加载文档题库 - 支持多种格式"""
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

    def set_delay_range(self, min_delay, max_delay):
        """设置打字延迟范围（保存到配置）"""
        config.set("typing.min_delay", min_delay)
        config.set("typing.max_delay", max_delay)
        config.save()

    def _type_answer(self, answer):
        """模拟人工打字"""
        typing_cfg = config.get("typing", {})
        use_clipboard = typing_cfg.get("use_clipboard", False)
        min_delay = typing_cfg.get("min_delay", 0.05)
        max_delay = typing_cfg.get("max_delay", 0.2)
        punctuation_delay = typing_cfg.get("punctuation_delay", 0.2)

        if use_clipboard:
            # 使用剪贴板方式输入
            original = pyperclip.paste()
            pyperclip.copy(answer)
            time.sleep(0.1)
            pyautogui.hotkey('ctrl', 'v')
            time.sleep(0.1)
            pyperclip.copy(original)
        else:
            # 逐个字符模拟输入
            for ch in answer:
                base_delay = random.uniform(min_delay, max_delay)
                if ch in ',.;:!?':
                    base_delay += punctuation_delay
                time.sleep(base_delay)
                pyautogui.typewrite(ch)

    def output_answer(self):
        """输出当前题目的答案"""
        if self.current_question and self.current_question in self.answers:
            answer = self.answers[self.current_question]
            threading.Thread(target=self._type_answer, args=(answer,), daemon=True).start()
            return True
        return False

    def output_ai_answer(self, question=None, context=""):
        """使用AI生成并输出答案，可指定问题"""
        if not self.ai_service.is_ready():
            return False

        if question is None:
            question = self.current_question
        if question:
            answer = self.ai_service.generate_answer(question, context)
            threading.Thread(target=self._type_answer, args=(answer,), daemon=True).start()
            return True
        return False

    def output_answer_from_clipboard(self):
        """基于当前剪贴板内容匹配并输出答案"""
        clipboard_text = self.get_clipboard_content()
        if not clipboard_text:
            return False
        best, ratio = match_question(clipboard_text, self.questions)
        if best:
            # 设置当前题目为匹配项（便于后续操作）
            self.set_current_question(best)
            self.output_answer()
            return True
        else:
            # 未匹配，尝试AI
            kb_cfg = config.get("knowledge_base", {})
            fallback_to_ai = kb_cfg.get("fallback_to_ai", True)
            if fallback_to_ai and self.ai_service.is_ready():
                # 使用剪贴板内容作为问题
                self.output_ai_answer(question=clipboard_text, context=clipboard_text)
                return True
        return False

    def _on_trigger(self, *args, **kwargs):
        """触发器回调（监听模式使用）"""
        kb_cfg = config.get("knowledge_base", {})
        fallback_to_ai = kb_cfg.get("fallback_to_ai", True)

        # 优先输出题库答案（当前选中的题目）
        if self.output_answer():
            return

        # 题库未匹配，尝试AI
        if fallback_to_ai and self.ai_service.is_ready():
            self.output_ai_answer()

    def start_listening(self, mode=None):
        """开始输入监听"""
        if not self.listening:
            self.listening = True

            if mode is None:
                mode = config.get("input.mode", "hotkey")

            input_cfg = config.get("input", {})
            handler_kwargs = {}

            if mode == "hotkey":
                handler_kwargs['hotkey'] = input_cfg.get("hotkey", "f9")  # 默认f9
            elif "mouse" in mode:
                handler_kwargs['button'] = input_cfg.get("mouse_button", "left")
                if input_cfg.get("enable_area_filter"):
                    area = input_cfg.get("trigger_area", {})
                    handler_kwargs['area_filter'] = (
                        area.get("x1", 0), area.get("y1", 0),
                        area.get("x2", 1920), area.get("y2", 1080)
                    )

            self.input_handler.set_callback(self._on_trigger)
            success = self.input_handler.start(mode, **handler_kwargs)

            if not success:
                self.listening = False
                return False

            return True
        return False

    def stop_listening(self):
        """停止输入监听"""
        self.listening = False
        self.input_handler.stop()

    def get_ai_status(self):
        """获取AI服务状态"""
        return self.ai_service.get_status()

    def test_ai_connection(self):
        """测试AI连接"""
        return self.ai_service.is_ready()

    # ========== 剪切板监听功能（支持多回调） ==========
    def start_clipboard_monitoring(self, callback=None):
        """启动剪切板监听，可注册回调"""
        if not self.clipboard_monitoring:
            self.clipboard_monitoring = True
            try:
                self.clipboard_content = pyperclip.paste() or ""
            except:
                self.clipboard_content = ""

            self.clipboard_listener = threading.Thread(
                target=self._clipboard_monitor_loop,
                daemon=True
            )
            self.clipboard_listener.start()

        if callback and callback not in self.clipboard_callbacks:
            self.clipboard_callbacks.append(callback)

    def stop_clipboard_monitoring(self):
        """停止剪切板监听"""
        self.clipboard_monitoring = False
        if self.clipboard_listener:
            self.clipboard_listener.join(timeout=1)
            self.clipboard_listener = None
        self.clipboard_callbacks.clear()

    def _clipboard_monitor_loop(self):
        """剪切板监听循环"""
        last_content = self.clipboard_content

        while self.clipboard_monitoring:
            try:
                current_content = pyperclip.paste() or ""
                if current_content != last_content and current_content.strip():
                    last_content = current_content
                    self.clipboard_content = current_content
                    # 调用所有注册的回调
                    for cb in self.clipboard_callbacks:
                        try:
                            cb(current_content)
                        except Exception as e:
                            print(f"剪切板回调错误: {e}")
            except Exception as e:
                print(f"剪切板监听错误: {e}")
            time.sleep(0.5)

    def get_clipboard_content(self):
        """获取当前剪切板内容"""
        return self.clipboard_content

    def refresh_clipboard(self):
        """手动刷新剪切板内容"""
        try:
            self.clipboard_content = pyperclip.paste() or ""
            return self.clipboard_content
        except:
            return ""

    # ========== 慢速输出功能 ==========
    def start_typing_to_current_window(self, content=None):
        """慢速输入到当前焦点窗口"""
        if self.is_typing:
            return False

        if content is None:
            content = self.clipboard_content

        if not content:
            return False

        self.typing_target_window = None
        self.typing_target_word = False
        self.is_typing = True

        self.typing_thread = threading.Thread(
            target=self._slow_typing_loop,
            args=(content,),
            daemon=True
        )
        self.typing_thread.start()
        return True

    def start_typing_to_word(self, content=None):
        """慢速输入到Word文档"""
        if self.is_typing:
            return False

        if content is None:
            content = self.clipboard_content

        if not content:
            return False

        self.typing_target_word = True
        self.typing_target_window = None
        self.is_typing = True

        self.typing_thread = threading.Thread(
            target=self._slow_typing_loop,
            args=(content,),
            daemon=True
        )
        self.typing_thread.start()
        return True

    def stop_typing(self):
        """停止当前的慢速输入"""
        self.is_typing = False

    def _slow_typing_loop(self, content):
        """慢速输入循环 - 一分钟3个字 = 20秒/字"""
        try:
            if self.typing_target_word:
                self._activate_word_window()

            chars = list(content)
            total_chars = len(chars)
            typed_count = 0

            for char in chars:
                if not self.is_typing:
                    break

                try:
                    pyautogui.write(char, interval=0)
                    typed_count += 1

                    if hasattr(self, 'on_typing_progress') and self.on_typing_progress:
                        self.on_typing_progress(typed_count, total_chars, char)

                except Exception as e:
                    print(f"输入错误: {e}")

                # 等待20秒（每分钟3字）
                for _ in range(20):
                    if not self.is_typing:
                        break
                    time.sleep(1)

            if hasattr(self, 'on_typing_complete') and self.on_typing_complete:
                self.on_typing_complete()

        except Exception as e:
            print(f"慢速输入错误: {e}")
        finally:
            self.is_typing = False

    def _activate_word_window(self):
        """激活Word窗口"""
        try:
            import pygetwindow as gw
            word_windows = gw.getWindowsWithTitle('Word')
            if not word_windows:
                word_windows = gw.getWindowsWithTitle('Microsoft Word')
            if not word_windows:
                word_windows = [w for w in gw.getAllWindows() if 'Word' in w.title or '.doc' in w.title]

            if word_windows:
                word_windows[0].activate()
                time.sleep(0.5)
                return True
            else:
                print("未找到Word窗口")
                return False
        except ImportError:
            print("pygetwindow未安装，无法激活Word窗口")
            return False
        except Exception as e:
            print(f"激活Word窗口错误: {e}")
            return False

    def is_currently_typing(self):
        """检查是否正在输入"""
        return self.is_typing

    def get_typing_progress(self):
        """获取当前输入进度"""
        if self.is_typing and hasattr(self, 'typing_progress'):
            return self.typing_progress
        return None
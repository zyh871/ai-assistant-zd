import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import threading
import time
import ctypes
import os
import logging
import pystray
from PIL import Image, ImageDraw
from core import AutoAnswerCore
from config import config
from input_handler import InputHandlerManager

logger = logging.getLogger(__name__)


class AnswerGUI:
    def __init__(self, core):
        self.core = core
        self.core.input_handler = InputHandlerManager()
        self.root = tk.Tk()
        self.root.title("自动化答题助手")
        self.root.geometry("800x680")
        self.random_pause_var = tk.BooleanVar(value=self.core.typing_random_pause)
        self.create_widgets()
        self.core.set_error_callback(self.on_core_error)
        self.core.set_confirm_callback(self.on_confirm_candidates)
        self.register_hotkey()
        self.root.protocol("WM_DELETE_WINDOW", self.hide_window)
        self.setup_tray()
        self.root.after(100, self._init_ollama_models)

    def register_hotkey(self):
        hotkey = config.get("input.hotkey", "f8")
        self.core.input_handler.register_global_hotkey(hotkey, self.on_hotkey)

    def on_hotkey(self):
        self.root.after(0, self.trigger_output)

    def create_widgets(self):
        frame_load = ttk.LabelFrame(self.root, text="题库管理", padding=5)
        frame_load.pack(fill="x", padx=10, pady=5)

        ttk.Button(frame_load, text="加载题库", command=self.load_bank).pack(side="left", padx=5)
        self.file_label = ttk.Label(frame_load, text="未加载题库")
        self.file_label.pack(side="left", padx=5)

        format_label = ttk.Label(frame_load, text=f"支持: {self.core.get_supported_formats()}", foreground="gray")
        format_label.pack(side="right", padx=10)

        frame_list = ttk.LabelFrame(self.root, text="题目列表", padding=5)
        frame_list.pack(fill="both", expand=True, padx=10, pady=5)

        self.tree = ttk.Treeview(frame_list, columns=("question",), show="headings")
        self.tree.heading("question", text="题目")
        self.tree.column("question", width=750)
        self.tree.pack(side="left", fill="both", expand=True)
        scrollbar = ttk.Scrollbar(frame_list, orient="vertical", command=self.tree.yview)
        scrollbar.pack(side="right", fill="y")
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.bind("<<TreeviewSelect>>", self.on_question_select)

        frame_current = ttk.Frame(self.root)
        frame_current.pack(fill="x", padx=10, pady=5)
        ttk.Label(frame_current, text="当前题目：").pack(side="left")
        self.current_label = ttk.Label(frame_current, text="无")
        self.current_label.pack(side="left")

        frame_trigger = ttk.Frame(self.root)
        frame_trigger.pack(fill="x", padx=10, pady=5)
        ttk.Button(frame_trigger, text="从剪贴板匹配并输出 (F8)", command=self.trigger_output).pack(side="left", padx=5)

        self.fallback_var = tk.BooleanVar(value=bool(config.get("knowledge_base.fallback_to_ai", True)))
        ttk.Checkbutton(frame_trigger, text="题库无可靠匹配时用 AI 生成",
                variable=self.fallback_var,
                command=self.on_fallback_change).pack(side="left", padx=10)

        frame_ai = ttk.LabelFrame(self.root, text="AI 模型提供者", padding=5)
        frame_ai.pack(fill="x", padx=10, pady=5)

        row_provider = ttk.Frame(frame_ai)
        row_provider.pack(fill="x", pady=(0, 5))

        ttk.Label(row_provider, text="当前提供者:", font=("", 9, "bold")).pack(side="left", padx=3)
        self.provider_indicator = tk.Canvas(row_provider, width=14, height=14, highlightthickness=0)
        self.provider_indicator.pack(side="left", padx=(0, 3))
        self.provider_indicator.create_oval(1, 1, 13, 13, fill="#4CAF50", outline="")
        self.provider_label = ttk.Label(row_provider, text="本地模型 (Ollama)", foreground="#2E7D32", font=("", 9, "bold"))
        self.provider_label.pack(side="left", padx=(0, 10))

        self.provider_status_label = ttk.Label(row_provider, text="", foreground="gray")
        self.provider_status_label.pack(side="left", padx=5)

        row_select = ttk.Frame(frame_ai)
        row_select.pack(fill="x", pady=2)

        self.provider_var = tk.StringVar(value=config.get("active_provider", "ollama"))
        ttk.Radiobutton(row_select, text="本地模型 (Ollama)", value="ollama",
                variable=self.provider_var, command=self._on_provider_selected).pack(side="left", padx=5)
        ttk.Radiobutton(row_select, text="云端API (ModelScope)", value="modelscope",
                variable=self.provider_var, command=self._on_provider_selected).pack(side="left", padx=5)

        row_action = ttk.Frame(frame_ai)
        row_action.pack(fill="x", pady=(5, 0))

        ttk.Button(row_action, text="切换提供者", command=self._switch_provider).pack(side="left", padx=3)
        ttk.Button(row_action, text="测试连接", command=self.test_ai).pack(side="left", padx=3)

        self.provider_model_label = ttk.Label(row_action, text="", foreground="gray")
        self.provider_model_label.pack(side="right", padx=5)

        self._create_ollama_panel()

        frame_typing = ttk.LabelFrame(self.root, text="打字设置", padding=5)
        frame_typing.pack(fill="x", padx=10, pady=5)

        ttk.Label(frame_typing, text="速度 (秒/字):").pack(side="left", padx=5)
        self.speed_var = tk.DoubleVar(value=self.core.typing_speed)
        speed_scale = ttk.Scale(frame_typing, from_=0.01, to=1.0, orient="horizontal",
                        variable=self.speed_var, command=self.on_speed_change)
        speed_scale.pack(side="left", fill="x", expand=True, padx=5)
        self.speed_label = ttk.Label(frame_typing, text=f"{self.core.typing_speed:.2f}s")
        self.speed_label.pack(side="left", padx=5)

        ttk.Checkbutton(frame_typing, text="随机卡顿", variable=self.random_pause_var,
                command=self.on_random_pause_change).pack(side="left", padx=10)

        self.status_var = tk.StringVar(value="就绪")
        status_bar = ttk.Label(self.root, textvariable=self.status_var, relief="sunken", anchor="w")
        status_bar.pack(side="bottom", fill="x")

        self.update_ai_status()
        self._update_provider_display()

    def _create_ollama_panel(self):
        frame_ollama = ttk.LabelFrame(self.root, text="Ollama 本地模型", padding=5)
        frame_ollama.pack(fill="x", padx=10, pady=5)

        row1 = ttk.Frame(frame_ollama)
        row1.pack(fill="x", pady=2)

        ttk.Label(row1, text="模型目录:").pack(side="left", padx=3)
        self.model_dir_var = tk.StringVar(value=config.get("ollama.model_directory", ""))
        self.model_dir_entry = ttk.Entry(row1, textvariable=self.model_dir_var, width=40)
        self.model_dir_entry.pack(side="left", padx=3)
        ttk.Button(row1, text="浏览", command=self._browse_model_dir).pack(side="left", padx=3)
        ttk.Button(row1, text="刷新", command=self._refresh_models).pack(side="left", padx=3)

        row2 = ttk.Frame(frame_ollama)
        row2.pack(fill="x", pady=2)

        ttk.Label(row2, text="选择模型:").pack(side="left", padx=3)
        self.model_combo = ttk.Combobox(row2, state="readonly", width=35)
        self.model_combo.pack(side="left", padx=3)
        self.model_combo.bind("<<ComboboxSelected>>", self._on_model_selected)

        self.model_size_label = ttk.Label(row2, text="", foreground="gray")
        self.model_size_label.pack(side="left", padx=5)

        row3 = ttk.Frame(frame_ollama)
        row3.pack(fill="x", pady=2)

        ttk.Button(row3, text="加载模型", command=self._load_selected_model).pack(side="left", padx=3)
        ttk.Button(row3, text="卸载模型", command=self._unload_selected_model).pack(side="left", padx=3)
        ttk.Button(row3, text="切换模型", command=self._switch_selected_model).pack(side="left", padx=3)

        self.active_model_label = ttk.Label(row3, text="活动模型: 无", foreground="blue")
        self.active_model_label.pack(side="right", padx=5)

        row4 = ttk.Frame(frame_ollama)
        row4.pack(fill="x", pady=2)

        self.ollama_status_label = ttk.Label(row4, text="Ollama: 未连接", foreground="gray")
        self.ollama_status_label.pack(side="left", padx=3)

    def _init_ollama_models(self):
        def init():
            self.root.after(0, lambda: self.status_var.set("正在检测本地模型..."))
            try:
                from ollama_api import OllamaClient, OllamaModelManager
                model_dir = self.model_dir_var.get()
                if model_dir and os.path.exists(model_dir):
                    self.root.after(0, lambda: self.status_var.set(f"扫描模型目录: {model_dir}"))
                    manager = OllamaModelManager(model_dir)
                    models = manager.get_available_models()
                    model_names = [m["name"] for m in models]
                    self.root.after(0, lambda: self._update_model_list(model_names, models))
                else:
                    self.root.after(0, lambda: self.status_var.set("模型目录不存在，跳过检测"))
                    self.root.after(0, lambda: self.ollama_status_label.config(
                        text="Ollama: 模型目录未设置", foreground="orange"))
            except Exception as e:
                self.root.after(0, lambda: self.status_var.set(f"模型检测失败: {e}"))
                self.root.after(0, lambda: self.ollama_status_label.config(
                    text=f"Ollama: 初始化失败", foreground="red"))

            self.root.after(0, lambda: self._update_active_model_display())

        threading.Thread(target=init, daemon=True).start()

    def _update_model_list(self, model_names, models_info):
        self.model_combo["values"] = model_names
        if model_names:
            active_model = config.get("ollama.active_model", "")
            default_model = config.get("ollama.default_model") or "qwen3.5:4b"
            if active_model and active_model in model_names:
                self.model_combo.set(active_model)
            elif default_model in model_names:
                self.model_combo.set(default_model)
            else:
                self.model_combo.current(0)
            self._on_model_selected(None)
        self._update_active_model_display()
        self.ollama_status_label.config(
            text=f"Ollama: 已检测到 {len(model_names)} 个模型",
            foreground="green"
        )
        self.status_var.set(f"模型检测完成: {len(model_names)} 个可用模型")

    def _on_model_selected(self, event):
        selected = self.model_combo.get()
        if not selected:
            return
        model_dir = self.model_dir_var.get()
        try:
            from ollama_api import OllamaModelManager
            manager = OllamaModelManager(model_dir)
            info = manager.get_model_info(selected)
            if info:
                size = info.get("size", "未知")
                loaded = info.get("loaded", False)
                self.model_size_label.config(
                    text=f"大小: {size} | 状态: {'已加载' if loaded else '未加载'}"
                )
            else:
                self.model_size_label.config(text="")
        except Exception:
            self.model_size_label.config(text="")

    def _load_selected_model(self):
        selected = self.model_combo.get()
        if not selected:
            messagebox.showwarning("警告", "请先选择一个模型")
            return
        self.status_var.set(f"正在加载模型 {selected}...")

        def load():
            ok, msg = self.core.load_ollama_model(selected)
            if ok:
                self.root.after(0, lambda: self.status_var.set(f"模型 {selected} 加载成功"))
            else:
                self.root.after(0, lambda: self.status_var.set(f"加载失败: {msg}"))
                self.root.after(0, lambda: messagebox.showerror("加载失败", msg))
            self.root.after(0, lambda: self._on_model_selected(None))
            self.root.after(0, self._update_active_model_display)

        threading.Thread(target=load, daemon=True).start()

    def _unload_selected_model(self):
        selected = self.model_combo.get()
        if not selected:
            messagebox.showwarning("警告", "请先选择一个模型")
            return
        self.status_var.set(f"正在卸载模型 {selected}...")

        def unload():
            ok, msg = self.core.unload_ollama_model(selected)
            if ok:
                self.root.after(0, lambda: self.status_var.set(f"模型 {selected} 卸载成功"))
            else:
                self.root.after(0, lambda: self.status_var.set(f"卸载失败: {msg}"))
                self.root.after(0, lambda: messagebox.showerror("卸载失败", msg))
            self.root.after(0, lambda: self._on_model_selected(None))
            self.root.after(0, self._update_active_model_display)

        threading.Thread(target=unload, daemon=True).start()

    def _switch_selected_model(self):
        selected = self.model_combo.get()
        if not selected:
            messagebox.showwarning("警告", "请先选择一个模型")
            return
        self.status_var.set(f"正在切换到模型 {selected}...")

        def switch():
            ok, msg = self.core.switch_ollama_model(selected)
            if ok:
                self.root.after(0, lambda: self.status_var.set(msg))
            else:
                self.root.after(0, lambda: self.status_var.set(f"切换失败: {msg}"))
                self.root.after(0, lambda: messagebox.showerror("切换失败", msg))
            self.root.after(0, lambda: self._on_model_selected(None))
            self.root.after(0, self._update_active_model_display)

        threading.Thread(target=switch, daemon=True).start()

    def _refresh_models(self):
        model_dir = self.model_dir_var.get()
        config.set("ollama.model_directory", model_dir)
        config.save()
        self._init_ollama_models()

    def _browse_model_dir(self):
        directory = filedialog.askdirectory(
            title="选择 Ollama 模型目录",
            initialdir=self.model_dir_var.get() or "D:\\"
        )
        if directory:
            self.model_dir_var.set(directory)
            config.set("ollama.model_directory", directory)
            config.save()
            self._init_ollama_models()

    def _update_active_model_display(self):
        active = config.get("ollama.active_model", "")
        if active:
            self.active_model_label.config(text=f"活动模型: {active}", foreground="blue")
        else:
            self.active_model_label.config(text="活动模型: 无", foreground="gray")

    def on_speed_change(self, value):
        speed = float(value)
        self.speed_label.config(text=f"{speed:.2f}s")
        self.core.typing_speed = speed
        config.set("typing.speed", speed)
        config.save()

    def on_random_pause_change(self):
        value = self.random_pause_var.get()
        self.core.typing_random_pause = value
        config.set("typing.random_pause", value)
        config.save()

    def load_bank(self):
        formats = [
            ("题库文件", "*.docx *.txt *.md *.json"),
            ("Word文档", "*.docx"),
            ("文本文件", "*.txt *.md"),
            ("JSON文件", "*.json"),
            ("所有文件", "*.*")
        ]
        file_path = filedialog.askopenfilename(filetypes=formats)
        if file_path:
            try:
                count = self.core.load_document(file_path)
                self.file_label.config(text=os.path.basename(file_path))
                self.update_question_list()
                if count:
                    self.status_var.set(f"已加载题库：{count}道题")
                else:
                    self.status_var.set("题库中未解析出任何题目，请检查文件格式")
            except Exception as e:
                logger.exception("题库加载失败")
                self.status_var.set(f"题库加载失败：{e}")
                messagebox.showerror("错误", f"加载失败：{e}")

    def update_question_list(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        for q in self.core.questions:
            self.tree.insert("", "end", values=(q,))
        if self.core.questions:
            self.tree.selection_set(self.tree.get_children()[0])
            self.core.set_current_question(self.core.questions[0])
            self.current_label.config(text=self.core.questions[0])
        else:
            self.current_label.config(text="无")

    def on_question_select(self, event):
        selected = self.tree.selection()
        if selected:
            question = self.tree.item(selected[0])['values'][0]
            self.core.set_current_question(question)
            self.current_label.config(text=question)

    def trigger_output(self):
        try:
            if self.core.output_answer_from_clipboard():
                self.current_label.config(text=self.core.current_question or "无")
                self.status_var.set("已输出答案")
            else:
                self.status_var.set("未匹配到题目且AI不可用或剪贴板为空")
        except Exception as e:
            logger.exception("答题分发过程异常")
            self.status_var.set(f"错误：{e}")

    def on_core_error(self, message):
        """接收 core 后台线程抛出的错误并显示到状态栏（可能在非主线程被调用）"""
        self.root.after(0, lambda: self.status_var.set(f"错误：{message}"))

    # ---------------------------------------------------------- 候选确认
    def on_confirm_candidates(self, candidates, query):
        """core 语义检索为中置信时回调（可能在热键线程），切回主线程弹窗"""
        self.root.after(0, lambda: self.show_candidate_window(candidates, query))

    @staticmethod
    def _score_label(score):
        if score >= 0.85:
            return "高"
        if score >= 0.72:
            return "中"
        return "低"

    def show_candidate_window(self, candidates, query):
        if not candidates:
            return

        # 记录弹窗前的目标窗口，输出前要还回去，否则会打进候选窗
        target_hwnd = 0
        try:
            target_hwnd = int(ctypes.windll.user32.GetForegroundWindow())
        except Exception:
            target_hwnd = 0

        old = getattr(self, "_cand_win", None)
        if old is not None:
            try:
                if old.winfo_exists():
                    old.destroy()
            except Exception:
                pass

        win = tk.Toplevel(self.root)
        self._cand_win = win
        win.title("匹配到多个相近题目")
        win.geometry("720x420")
        win.minsize(560, 320)
        win.attributes("-topmost", True)
        win.transient(self.root)

        ttk.Label(win, text="剪贴板里的问题：", font=("", 9, "bold")).pack(
            anchor="w", padx=12, pady=(10, 2)
        )
        shown = query if len(query) <= 160 else query[:160] + "…"
        ttk.Label(win, text=shown, wraplength=680, foreground="#444").pack(
            anchor="w", padx=12
        )
        ttk.Label(
            win,
            text="语义检索不确定是哪一题。选中候选输出，或确认题库没有时让 AI 回答。",
            foreground="gray",
        ).pack(anchor="w", padx=12, pady=(8, 4))

        frame = ttk.Frame(win)
        frame.pack(fill="both", expand=True, padx=12, pady=4)

        tree = ttk.Treeview(
            frame, columns=("score", "question"), show="headings", selectmode="browse"
        )
        tree.heading("score", text="置信度")
        tree.heading("question", text="候选题")
        tree.column("score", width=72, anchor="center", stretch=False)
        tree.column("question", width=600)
        for h in candidates[:5]:
            tree.insert("", "end", values=(self._score_label(h.score), h.question))
        tree.pack(side="left", fill="both", expand=True)
        sb = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
        sb.pack(side="right", fill="y")
        tree.configure(yscrollcommand=sb.set)

        children = tree.get_children()
        if children:
            tree.selection_set(children[0])
            tree.focus(children[0])

        def chosen():
            sel = tree.selection()
            if not sel:
                return None
            i = tree.index(sel[0])
            if 0 <= i < len(candidates):
                return candidates[i]
            return None

        def do_output(event=None):
            hit = chosen()
            if hit is None:
                return
            win.destroy()
            self._restore_focus_and_output(target_hwnd, hit)

        def do_ai_answer():
            win.destroy()
            self.status_var.set("已选择 AI 回答，正在生成...")
            self._restore_focus_and_ai_answer(target_hwnd, query)

        bar = ttk.Frame(win)
        bar.pack(fill="x", padx=12, pady=10)
        ttk.Button(bar, text="输出选中答案", command=do_output).pack(side="right", padx=4)
        ttk.Button(bar, text="题库没有，用 AI 回答", command=do_ai_answer).pack(side="right", padx=4)
        ttk.Button(bar, text="取消", command=win.destroy).pack(side="right", padx=4)

        tree.bind("<Double-1>", do_output)
        self._cand_output = do_output
        win.bind("<Return>", do_output)
        win.bind("<Escape>", lambda e: win.destroy())
        win.deiconify()
        win.lift()
        tree.focus_set()

    def _restore_focus_and_output(self, target_hwnd, hit):
        """把焦点还给原来的目标窗口，再开始逐字输出"""

        def worker():
            self._restore_target_focus(target_hwnd)
            self.core.output_text(hit.answer, hit.question)

        threading.Thread(target=worker, daemon=True).start()

    def _restore_focus_and_ai_answer(self, target_hwnd, query):
        """恢复原目标窗口焦点后，让 AI 生成并输出答案"""

        def worker():
            self._restore_target_focus(target_hwnd)
            self.core.output_ai_answer(query)

        threading.Thread(target=worker, daemon=True).start()

    @staticmethod
    def _restore_target_focus(target_hwnd):
        try:
            time.sleep(0.15)
            if target_hwnd:
                user32 = ctypes.windll.user32
                user32.ShowWindow(target_hwnd, 9)  # SW_RESTORE
                user32.SetForegroundWindow(target_hwnd)
                user32.BringWindowToTop(target_hwnd)
                time.sleep(0.12)
        except Exception:
            logger.exception("恢复目标窗口焦点失败")

    def on_fallback_change(self):
        value = bool(self.fallback_var.get())
        config.set("knowledge_base.fallback_to_ai", value)
        config.save()
        self.status_var.set(f"题库未命中时{'使用' if value else '不使用'} AI 生成答案")

    def test_ai(self):
        def test():
            self.root.after(0, lambda: self.status_var.set("正在测试连接..."))
            provider = self.core.get_active_provider()
            if provider == "ollama":
                ok = self.core.test_ollama_connection()
                self.root.after(0, lambda: self._update_provider_display())
                if ok:
                    self.root.after(0, lambda: messagebox.showinfo("成功", "Ollama 本地模型连接正常"))
                else:
                    self.root.after(0, lambda: messagebox.showwarning("警告", "Ollama 服务未启动或模型未加载"))
            else:
                ok = self.core.test_ai_connection()
                self.root.after(0, lambda: self._update_provider_display())
                if ok:
                    self.root.after(0, lambda: messagebox.showinfo("成功", "ModelScope API 连接正常"))
                else:
                    self.root.after(0, lambda: messagebox.showwarning("警告", "ModelScope 服务未就绪，请检查 API Key"))
        threading.Thread(target=test, daemon=True).start()

    def _on_provider_selected(self):
        self._switch_provider()

    def _switch_provider(self):
        target = self.provider_var.get()
        current = self.core.get_active_provider()
        if target == current:
            self.status_var.set(f"当前已使用 {self.core.get_provider_display_name()}")
            return

        self.status_var.set(f"正在切换到 {self.core.get_provider_display_name(target)}...")

        def do_switch():
            ok, msg = self.core.switch_provider(target)
            if ok:
                self.root.after(0, lambda: self.status_var.set(msg))
                self.root.after(0, self._update_provider_display)
            else:
                self.root.after(0, lambda: self.status_var.set(f"切换失败: {msg}"))
                self.root.after(0, lambda: messagebox.showerror("切换失败", msg))

        threading.Thread(target=do_switch, daemon=True).start()

    def _update_provider_display(self):
        provider = self.core.get_active_provider()
        display = self.core.get_provider_display_name(provider)

        if provider == "ollama":
            self.provider_label.config(text="本地模型 (Ollama)", foreground="#2E7D32")
            self.provider_indicator.delete("all")
            self.provider_indicator.create_oval(1, 1, 13, 13, fill="#4CAF50", outline="")
            ollama_status = self.core.get_ollama_status()
            active_model = ollama_status.get("active_model", "")
            model_text = f" | 模型: {active_model}" if active_model else " | 模型: 未加载"
            self.provider_status_label.config(text=f"状态: {ollama_status.get('status', '未知')}{model_text}")
        elif provider == "modelscope":
            self.provider_label.config(text="云端API (ModelScope)", foreground="#1565C0")
            self.provider_indicator.delete("all")
            self.provider_indicator.create_oval(1, 1, 13, 13, fill="#2196F3", outline="")
            ai_status = self.core.ai_service.get_status()
            ready = ai_status.get("enabled", False)
            model_name = self.core.ai_service.model
            status_text = f"就绪 | 模型: {model_name}" if ready else "未就绪"
            self.provider_status_label.config(text=status_text)

        self.provider_model_label.config(text=display)
        self.provider_var.set(provider)

    def update_ai_status(self):
        self._update_provider_display()

    def setup_tray(self):
        image = Image.new('RGB', (64, 64), color='blue')
        draw = ImageDraw.Draw(image)
        draw.rectangle((16, 16, 48, 48), fill='white')
        menu = pystray.Menu(
            pystray.MenuItem("显示窗口", self.show_window),
            pystray.MenuItem("退出", self.quit_app)
        )
        self.tray_icon = pystray.Icon("answer_helper", image, "答题助手", menu)

    def show_window(self):
        self.root.deiconify()
        self.root.lift()

    def hide_window(self):
        self.root.withdraw()

    def quit_app(self):
        self.core.input_handler.unregister_all_global_hotkeys()
        config.save()
        if self.tray_icon:
            self.tray_icon.stop()
        self.root.quit()
        self.root.destroy()

    def run(self):
        threading.Thread(target=self.tray_icon.run, daemon=True).start()
        self.root.mainloop()

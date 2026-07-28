import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import threading
import os
import pystray
from PIL import Image, ImageDraw
from core import AutoAnswerCore
from config import config
from input_handler import InputHandlerManager


class AnswerGUI:
    def __init__(self, core):
        self.core = core
        self.core.input_handler = InputHandlerManager()
        self.root = tk.Tk()
        self.root.title("自动化答题助手")
        self.root.geometry("800x680")
        self.random_pause_var = tk.BooleanVar(value=self.core.typing_random_pause)
        self.create_widgets()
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
            if active_model and active_model in model_names:
                self.model_combo.set(active_model)
            elif "qwen3:4b" in model_names:
                self.model_combo.set("qwen3:4b")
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
        model_dir = self.model_dir_var.get()
        self.status_var.set(f"正在加载模型 {selected}...")

        def load():
            try:
                from ollama_api import OllamaClient
                client = OllamaClient(model_directory=model_dir)
                result = client.load_model(selected)
                config.set("ollama.active_model", selected)
                config.save()
                self.root.after(0, lambda: self.status_var.set(f"模型 {selected} 加载成功"))
                self.root.after(0, self._on_model_selected, None)
                self.root.after(0, self._update_active_model_display)
            except Exception as e:
                self.root.after(0, lambda: self.status_var.set(f"加载失败: {e}"))
                self.root.after(0, lambda: messagebox.showerror("加载失败", str(e)))

        threading.Thread(target=load, daemon=True).start()

    def _unload_selected_model(self):
        selected = self.model_combo.get()
        if not selected:
            messagebox.showwarning("警告", "请先选择一个模型")
            return
        model_dir = self.model_dir_var.get()
        self.status_var.set(f"正在卸载模型 {selected}...")

        def unload():
            try:
                from ollama_api import OllamaClient
                client = OllamaClient(model_directory=model_dir)
                client.unload_model(selected)
                if config.get("ollama.active_model") == selected:
                    config.set("ollama.active_model", "")
                    config.save()
                self.root.after(0, lambda: self.status_var.set(f"模型 {selected} 卸载成功"))
                self.root.after(0, self._on_model_selected, None)
                self.root.after(0, self._update_active_model_display)
            except Exception as e:
                self.root.after(0, lambda: self.status_var.set(f"卸载失败: {e}"))
                self.root.after(0, lambda: messagebox.showerror("卸载失败", str(e)))

        threading.Thread(target=unload, daemon=True).start()

    def _switch_selected_model(self):
        selected = self.model_combo.get()
        if not selected:
            messagebox.showwarning("警告", "请先选择一个模型")
            return
        model_dir = self.model_dir_var.get()
        self.status_var.set(f"正在切换到模型 {selected}...")

        def switch():
            try:
                from ollama_api import OllamaClient
                client = OllamaClient(model_directory=model_dir)
                current = config.get("ollama.active_model", "")
                result = client.switch_model(selected, unload_previous=True)
                config.set("ollama.active_model", selected)
                config.save()
                prev = result.get("previous_model", "无")
                self.root.after(0, lambda: self.status_var.set(
                    f"已从 {prev} 切换到 {selected}"))
                self.root.after(0, self._on_model_selected, None)
                self.root.after(0, self._update_active_model_display)
            except Exception as e:
                self.root.after(0, lambda: self.status_var.set(f"切换失败: {e}"))
                self.root.after(0, lambda: messagebox.showerror("切换失败", str(e)))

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
            ("题库文件", "*.docx *.pdf *.txt *.md *.json"),
            ("Word文档", "*.docx"),
            ("PDF文件", "*.pdf"),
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
                self.status_var.set(f"已加载题库：{count}道题")
            except Exception as e:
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

    def on_question_select(self, event):
        selected = self.tree.selection()
        if selected:
            question = self.tree.item(selected[0])['values'][0]
            self.core.set_current_question(question)
            self.current_label.config(text=question)

    def trigger_output(self):
        if self.core.output_answer_from_clipboard():
            self.status_var.set("已输出答案")
        else:
            self.status_var.set("未匹配到题目且AI不可用或剪贴板为空")

    def test_ai(self):
        def test():
            self.status_var.set("正在测试连接...")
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
                    try:
                        result = self.core.ai_service.generate_answer("test")
                        if result.startswith("错误"):
                            self.root.after(0, lambda: messagebox.showwarning("警告", f"ModelScope 连接失败：{result}"))
                        else:
                            self.root.after(0, lambda: messagebox.showinfo("成功", "ModelScope API 连接正常"))
                    except Exception as e:
                        self.root.after(0, lambda: messagebox.showwarning("警告", f"ModelScope 连接失败：{str(e)}"))
                else:
                    self.root.after(0, lambda: messagebox.showwarning("警告", "ModelScope 服务未就绪，请检查 API Key"))
        threading.Thread(target=test, daemon=True).start()

    def _on_provider_selected(self):
        pass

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

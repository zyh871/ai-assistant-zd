import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import threading
import pystray
from PIL import Image, ImageDraw
import os
from core import AutoAnswerCore
from utils import get_clipboard_text, match_question
from config import config

class ClipboardTyperGUI:
    """剪切板慢速输出工具GUI - 独立窗口"""

    def __init__(self, core):
        self.core = core
        self.root = tk.Toplevel()
        self.root.title("剪切板慢速输出工具")
        self.root.geometry("600x500")
        self.root.withdraw()

        self._register_hotkeys()
        self.create_widgets()
        self._start_clipboard_monitoring()
        self.root.protocol("WM_DELETE_WINDOW", self.hide_window)

    def _register_hotkeys(self):
        hotkey_current = config.get("slow_typing.hotkey_to_current_window", "f9")
        hotkey_word = config.get("slow_typing.hotkey_to_word", "f10")
        hotkey_stop = config.get("slow_typing.hotkey_stop", "esc")

        self.core.input_handler.register_global_hotkey(
            hotkey_current,
            self.on_hotkey_to_current_window
        )
        self.core.input_handler.register_global_hotkey(
            hotkey_word,
            self.on_hotkey_to_word
        )
        self.core.input_handler.register_global_hotkey(
            hotkey_stop,
            self.on_hotkey_stop
        )

    def _start_clipboard_monitoring(self):
        def on_change(content):
            self.root.after(0, lambda: self.update_clipboard_display(content))
        self.core.start_clipboard_monitoring(callback=on_change)

    def create_widgets(self):
        # 标题
        title_label = ttk.Label(
            self.root,
            text="剪切板慢速输出工具",
            font=("微软雅黑", 14, "bold")
        )
        title_label.pack(pady=10)

        # 剪切板内容区域
        frame_clipboard = ttk.LabelFrame(self.root, text="当前剪切板内容", padding=10)
        frame_clipboard.pack(fill="both", expand=True, padx=10, pady=5)

        self.clipboard_text = tk.Text(
            frame_clipboard,
            height=8,
            width=60,
            wrap="word",
            state="disabled"
        )
        self.clipboard_text.pack(fill="both", expand=True)

        btn_frame = ttk.Frame(frame_clipboard)
        btn_frame.pack(fill="x", pady=5)
        ttk.Button(btn_frame, text="刷新剪切板", command=self.refresh_clipboard).pack(side="left", padx=5)

        # 快捷键说明区域
        frame_hotkeys = ttk.LabelFrame(self.root, text="快捷键说明", padding=10)
        frame_hotkeys.pack(fill="x", padx=10, pady=5)

        hotkey_current = config.get("slow_typing.hotkey_to_current_window", "f9")
        hotkey_word = config.get("slow_typing.hotkey_to_word", "f10")
        hotkey_stop = config.get("slow_typing.hotkey_stop", "esc")

        ttk.Label(
            frame_hotkeys,
            text=f"发送到当前窗口: {hotkey_current}  |  发送到Word文档: {hotkey_word}  |  停止输出: {hotkey_stop}"
        ).pack()
        ttk.Label(
            frame_hotkeys,
            text="输出速度: 1分钟3个字 (20秒/字)",
            foreground="blue"
        ).pack(pady=5)

        # 输出控制区域
        frame_control = ttk.Frame(self.root)
        frame_control.pack(fill="x", padx=10, pady=10)

        ttk.Button(frame_control, text="发送到当前窗口", command=self.send_to_current_window).pack(side="left", padx=5)
        ttk.Button(frame_control, text="发送到Word文档", command=self.send_to_word).pack(side="left", padx=5)
        ttk.Button(frame_control, text="停止输出", command=self.stop_output).pack(side="left", padx=5)

        # 状态显示区域
        frame_status = ttk.LabelFrame(self.root, text="状态", padding=10)
        frame_status.pack(fill="x", padx=10, pady=5)

        self.status_var = tk.StringVar(value="就绪 - 等待新剪切板内容...")
        ttk.Label(frame_status, textvariable=self.status_var).pack()

        self.progress_var = tk.StringVar(value="")
        self.progress_label = ttk.Label(frame_status, textvariable=self.progress_var, foreground="green")
        self.progress_label.pack()

    def update_clipboard_display(self, content):
        self.clipboard_text.config(state="normal")
        self.clipboard_text.delete("1.0", tk.END)
        display_content = content[:500] + "..." if len(content) > 500 else content
        self.clipboard_text.insert("1.0", display_content)
        self.clipboard_text.config(state="disabled")
        self.status_var.set(f"检测到新内容 ({len(content)} 字符)")
        self.progress_var.set("")

    def refresh_clipboard(self):
        content = self.core.refresh_clipboard()
        if content:
            self.update_clipboard_display(content)
        else:
            self.status_var.set("剪切板为空")

    def send_to_current_window(self):
        if self.core.is_currently_typing():
            messagebox.showwarning("警告", "正在输出中，请等待完成或按停止")
            return
        content = self.core.get_clipboard_content()
        if not content:
            messagebox.showwarning("警告", "剪切板为空")
            return
        if self.core.start_typing_to_current_window():
            self.status_var.set("正在慢速输出到当前窗口...")
            self.core.on_typing_progress = self.update_typing_progress
            self.core.on_typing_complete = self.on_typing_complete
        else:
            messagebox.showerror("错误", "启动输出失败")

    def send_to_word(self):
        if self.core.is_currently_typing():
            messagebox.showwarning("警告", "正在输出中，请等待完成或按停止")
            return
        content = self.core.get_clipboard_content()
        if not content:
            messagebox.showwarning("警告", "剪切板为空")
            return
        if self.core.start_typing_to_word():
            self.status_var.set("正在慢速输出到Word文档...")
            self.core.on_typing_progress = self.update_typing_progress
            self.core.on_typing_complete = self.on_typing_complete
        else:
            messagebox.showerror("错误", "启动输出失败")

    def stop_output(self):
        self.core.stop_typing()
        self.status_var.set("输出已停止")
        self.progress_var.set("")

    def update_typing_progress(self, current, total, char):
        self.root.after(0, lambda: self.progress_var.set(
            f"进度: {current}/{total} 字符 (当前: '{char}')"
        ))

    def on_typing_complete(self):
        self.root.after(0, lambda: self.status_var.set("输出完成！"))
        self.root.after(0, lambda: self.progress_var.set(""))

    def on_hotkey_to_current_window(self):
        self.root.after(0, self.send_to_current_window)

    def on_hotkey_to_word(self):
        self.root.after(0, self.send_to_word)

    def on_hotkey_stop(self):
        self.root.after(0, self.stop_output)

    def show_window(self):
        self.root.deiconify()
        self.root.lift()

    def hide_window(self):
        self.root.withdraw()

    def close(self):
        self.core.stop_clipboard_monitoring()
        self.core.input_handler.unregister_all_global_hotkeys()
        self.core.stop_typing()
        self.root.destroy()


class AnswerGUI:
    def __init__(self, core):
        self.core = core
        self.root = tk.Tk()
        self.root.title("自动化答题助手 v2.0")
        self.root.geometry("700x600")
        self.create_widgets()
        self.tray_icon = None
        self.setup_tray()
        self.root.protocol("WM_DELETE_WINDOW", self.hide_window)

        # 注册独立F8热键（始终有效）
        self.core.input_handler.register_global_hotkey('f8', self.on_f8_output)

        # 启动剪切板监听（用于自动匹配）
        self._start_clipboard_monitoring()

        self.clipboard_typer_gui = None

    def _start_clipboard_monitoring(self):
        def on_clipboard_change(content):
            self.root.after(0, lambda: self._auto_match_clipboard(content))
        self.core.start_clipboard_monitoring(callback=on_clipboard_change)

    def _auto_match_clipboard(self, content):
        """自动匹配剪贴板内容并更新UI"""
        if not self.core.questions:
            return
        best, ratio = match_question(content, self.core.questions)
        if best:
            self.match_result_label.config(text=f"自动匹配: {best[:30]}... (相似度{ratio:.2f})")
            for item in self.tree.get_children():
                if self.tree.item(item)['values'][0] == best:
                    self.tree.selection_set(item)
                    self.tree.focus(item)
                    self.tree.see(item)
                    break
        else:
            self.match_result_label.config(text="未自动匹配到题目")

    def on_f8_output(self):
        """独立F8热键回调"""
        self.root.after(0, self._do_f8_output)

    def _do_f8_output(self):
        if self.core.output_answer_from_clipboard():
            self.status_var.set("已输出匹配答案")
        else:
            self.status_var.set("未匹配到题目且AI不可用")

    def create_widgets(self):
        # 题库加载区域
        frame_load = ttk.LabelFrame(self.root, text="题库管理", padding=5)
        frame_load.pack(fill="x", padx=10, pady=5)

        ttk.Button(frame_load, text="加载题库", command=self.load_bank).pack(side="left", padx=5)
        self.file_label = ttk.Label(frame_load, text="未加载题库")
        self.file_label.pack(side="left", padx=5)

        format_label = ttk.Label(frame_load, text=f"支持: {self.core.get_supported_formats()}",
                                  foreground="gray")
        format_label.pack(side="right", padx=10)

        # 题库列表
        frame_list = ttk.LabelFrame(self.root, text="题目列表", padding=5)
        frame_list.pack(fill="both", expand=True, padx=10, pady=5)

        self.tree = ttk.Treeview(frame_list, columns=("question",), show="headings")
        self.tree.heading("question", text="题目")
        self.tree.column("question", width=600)
        self.tree.pack(side="left", fill="both", expand=True)
        scrollbar = ttk.Scrollbar(frame_list, orient="vertical", command=self.tree.yview)
        scrollbar.pack(side="right", fill="y")
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.bind("<<TreeviewSelect>>", self.on_question_select)

        # 当前选中题目
        frame_current = ttk.Frame(self.root)
        frame_current.pack(fill="x", padx=10, pady=5)
        ttk.Label(frame_current, text="当前题目：").pack(side="left")
        self.current_label = ttk.Label(frame_current, text="无")
        self.current_label.pack(side="left")

        # 剪贴板匹配
        frame_match = ttk.Frame(self.root)
        frame_match.pack(fill="x", padx=10, pady=5)
        ttk.Button(frame_match, text="从剪贴板匹配题目", command=self.match_from_clipboard).pack(side="left", padx=5)
        self.match_result_label = ttk.Label(frame_match, text="")
        self.match_result_label.pack(side="left", padx=5)

        # 触发设置区域
        frame_trigger = ttk.LabelFrame(self.root, text="触发设置", padding=5)
        frame_trigger.pack(fill="x", padx=10, pady=5)

        ttk.Label(frame_trigger, text="触发方式：").grid(row=0, column=0, sticky="w", padx=5)
        self.trigger_mode = tk.StringVar(value=config.get("input.mode", "hotkey"))
        mode_combo = ttk.Combobox(frame_trigger, textvariable=self.trigger_mode,
                                   values=["hotkey", "mouse_polling", "mouse_pynput"],
                                   state="readonly", width=15)
        mode_combo.grid(row=0, column=1, padx=5)
        mode_combo.bind("<<ComboboxSelected>>", self.on_mode_change)

        ttk.Label(frame_trigger, text="热键：").grid(row=0, column=2, sticky="w", padx=5)
        self.hotkey_var = tk.StringVar(value=config.get("input.hotkey", "f9"))
        ttk.Entry(frame_trigger, textvariable=self.hotkey_var, width=10).grid(row=0, column=3, padx=5)
        ttk.Button(frame_trigger, text="设置", command=self.set_trigger_hotkey).grid(row=0, column=4, padx=5)

        ttk.Label(frame_trigger, text="鼠标按钮：").grid(row=0, column=5, sticky="w", padx=5)
        self.mouse_button = tk.StringVar(value=config.get("input.mouse_button", "left"))
        button_combo = ttk.Combobox(frame_trigger, textvariable=self.mouse_button,
                                     values=["left", "right", "middle"],
                                     state="readonly", width=8)
        button_combo.grid(row=0, column=6, padx=5)

        self.enable_area = tk.BooleanVar(value=config.get("input.enable_area_filter", False))
        ttk.Checkbutton(frame_trigger, text="启用区域过滤",
                        variable=self.enable_area,
                        command=self.toggle_area_filter).grid(row=1, column=0, columnspan=2, sticky="w", padx=5)

        # 打字设置
        frame_settings = ttk.LabelFrame(self.root, text="打字设置", padding=5)
        frame_settings.pack(fill="x", padx=10, pady=5)

        ttk.Label(frame_settings, text="最小延迟(秒):").grid(row=0, column=0, sticky="w", padx=5)
        self.min_delay_var = tk.DoubleVar(value=config.get("typing.min_delay", 0.05))
        ttk.Entry(frame_settings, textvariable=self.min_delay_var, width=8).grid(row=0, column=1, padx=5)

        ttk.Label(frame_settings, text="最大延迟(秒):").grid(row=0, column=2, sticky="w", padx=5)
        self.max_delay_var = tk.DoubleVar(value=config.get("typing.max_delay", 0.2))
        ttk.Entry(frame_settings, textvariable=self.max_delay_var, width=8).grid(row=0, column=3, padx=5)

        ttk.Button(frame_settings, text="应用延迟", command=self.apply_delay).grid(row=0, column=4, padx=10)

        self.use_clipboard = tk.BooleanVar(value=config.get("typing.use_clipboard", False))
        ttk.Checkbutton(frame_settings, text="使用剪贴板输入(更快)",
                        variable=self.use_clipboard,
                        command=self.toggle_clipboard_mode).grid(row=0, column=5, padx=10)

        # AI设置区域
        frame_ai = ttk.LabelFrame(self.root, text="AI设置", padding=5)
        frame_ai.pack(fill="x", padx=10, pady=5)

        ttk.Label(frame_ai, text="AI模式：").grid(row=0, column=0, sticky="w", padx=5)
        self.ai_enabled = tk.BooleanVar(value=config.get("knowledge_base.fallback_to_ai", True))
        ttk.Checkbutton(frame_ai, text="题库未匹配时使用AI",
                        variable=self.ai_enabled,
                        command=self.toggle_ai_fallback).grid(row=0, column=1, sticky="w", padx=5)

        self.ai_status_label = ttk.Label(frame_ai, text="AI状态: 未初始化")
        self.ai_status_label.grid(row=0, column=2, padx=10)

        ttk.Button(frame_ai, text="测试AI连接", command=self.test_ai).grid(row=0, column=3, padx=5)

        # 控制按钮
        frame_control = ttk.Frame(self.root)
        frame_control.pack(fill="x", padx=10, pady=10)

        self.listen_var = tk.BooleanVar(value=False)
        self.listen_check = ttk.Checkbutton(frame_control, text="开启监听", variable=self.listen_var,
                                            command=self.toggle_listening)
        self.listen_check.pack(side="left", padx=5)

        ttk.Button(frame_control, text="输出题库答案", command=self.output_from_db).pack(side="left", padx=5)
        ttk.Button(frame_control, text="AI生成答案", command=self.output_from_ai).pack(side="left", padx=5)
        ttk.Button(frame_control, text="剪切板慢速输出", command=self.open_clipboard_typer).pack(side="left", padx=5)

        # 状态栏
        self.status_var = tk.StringVar(value="就绪")
        status_bar = ttk.Label(self.root, textvariable=self.status_var, relief="sunken", anchor="w")
        status_bar.pack(side="bottom", fill="x")

        self.update_ai_status()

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

    def match_from_clipboard(self):
        text = get_clipboard_text()
        if not text:
            self.match_result_label.config(text="剪贴板为空")
            return
        best, ratio = match_question(text, self.core.questions)
        if best:
            self.match_result_label.config(text=f"匹配: {best[:30]}... (相似度{ratio:.2f})")
            for item in self.tree.get_children():
                if self.tree.item(item)['values'][0] == best:
                    self.tree.selection_set(item)
                    self.tree.focus(item)
                    self.tree.see(item)
                    break
        else:
            self.match_result_label.config(text="未找到匹配题目")

    def apply_delay(self):
        try:
            min_d = self.min_delay_var.get()
            max_d = self.max_delay_var.get()
            if min_d > max_d:
                raise ValueError("最小延迟不能大于最大延迟")
            self.core.set_delay_range(min_d, max_d)
            self.status_var.set("延迟设置已应用")
        except Exception as e:
            messagebox.showerror("输入错误", str(e))

    def on_mode_change(self, event=None):
        mode = self.trigger_mode.get()
        config.set("input.mode", mode)
        config.save()
        if self.listen_var.get():
            self.core.stop_listening()
            self.core.start_listening(mode)

    def set_trigger_hotkey(self):
        hotkey = self.hotkey_var.get().strip()
        if hotkey:
            config.set("input.hotkey", hotkey)
            config.save()
            self.status_var.set(f"热键已设置为: {hotkey}")
            if self.listen_var.get():
                self.core.stop_listening()
                self.core.start_listening("hotkey")

    def toggle_area_filter(self):
        enabled = self.enable_area.get()
        config.set("input.enable_area_filter", enabled)
        config.save()
        self.status_var.set(f"区域过滤: {'启用' if enabled else '关闭'}")

    def toggle_clipboard_mode(self):
        enabled = self.use_clipboard.get()
        config.set("typing.use_clipboard", enabled)
        config.save()
        self.status_var.set(f"剪贴板输入: {'启用' if enabled else '关闭'}")

    def toggle_ai_fallback(self):
        enabled = self.ai_enabled.get()
        config.set("knowledge_base.fallback_to_ai", enabled)
        config.save()
        self.status_var.set(f"AI回退: {'启用' if enabled else '关闭'}")

    def toggle_listening(self):
        mode = self.trigger_mode.get()
        if self.listen_var.get():
            self.core.start_listening(mode)
            self.status_var.set(f"监听已开启 ({mode})")
        else:
            self.core.stop_listening()
            self.status_var.set("监听已关闭")

    def output_from_db(self):
        if self.core.output_answer():
            self.status_var.set("已输出题库答案")
        else:
            self.status_var.set("当前无题目或答案")

    def output_from_ai(self):
        if self.core.output_ai_answer():
            self.status_var.set("AI答案生成中...")
        else:
            messagebox.showwarning("警告", "AI服务未启用或不可用")

    def test_ai(self):
        def test():
            self.status_var.set("正在测试AI连接...")
            is_ready = self.core.test_ai_connection()
            self.root.after(0, lambda: self.update_ai_status())
            if is_ready:
                self.root.after(0, lambda: messagebox.showinfo("成功", "AI服务连接正常！"))
            else:
                self.root.after(0, lambda: messagebox.showwarning("警告", "AI服务连接失败，请检查Ollama是否启动"))
        threading.Thread(target=test, daemon=True).start()

    def update_ai_status(self):
        status = self.core.get_ai_status()
        status_text = f"AI状态: {status.get('status', '未知')}"
        if status.get('provider'):
            status_text += f" ({status['provider']})"
        self.ai_status_label.config(text=status_text)

    def setup_tray(self):
        image = Image.new('RGB', (64, 64), color='blue')
        draw = ImageDraw.Draw(image)
        draw.rectangle((16, 16, 48, 48), fill='white')
        menu = pystray.Menu(
            pystray.MenuItem("显示", self.show_window),
            pystray.MenuItem("退出", self.quit_app)
        )
        self.tray_icon = pystray.Icon("answer_helper", image, "答题助手", menu)

    def show_window(self):
        self.root.deiconify()
        self.root.lift()

    def hide_window(self):
        self.root.withdraw()

    def open_clipboard_typer(self):
        if self.clipboard_typer_gui is None:
            self.clipboard_typer_gui = ClipboardTyperGUI(self.core)
        self.clipboard_typer_gui.show_window()

    def quit_app(self):
        if self.clipboard_typer_gui:
            try:
                self.clipboard_typer_gui.close()
            except:
                pass
        self.core.stop_listening()
        self.core.stop_clipboard_monitoring()
        self.core.input_handler.unregister_all_global_hotkeys()
        config.save()
        if self.tray_icon:
            self.tray_icon.stop()
        self.root.quit()
        self.root.destroy()

    def run(self):
        threading.Thread(target=self.tray_icon.run, daemon=True).start()
        self.root.mainloop()
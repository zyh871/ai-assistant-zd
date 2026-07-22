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
        self.root.geometry("700x550")
        self.random_pause_var = tk.BooleanVar(value=self.core.typing_random_pause)
        self.create_widgets()
        self.register_hotkey()
        self.root.protocol("WM_DELETE_WINDOW", self.hide_window)
        self.setup_tray()

    def register_hotkey(self):
        hotkey = config.get("input.hotkey", "f8")
        self.core.input_handler.register_global_hotkey(hotkey, self.on_hotkey)

    def on_hotkey(self):
        self.root.after(0, self.trigger_output)

    def create_widgets(self):
        # 题库加载区域
        frame_load = ttk.LabelFrame(self.root, text="题库管理", padding=5)
        frame_load.pack(fill="x", padx=10, pady=5)

        ttk.Button(frame_load, text="加载题库", command=self.load_bank).pack(side="left", padx=5)
        self.file_label = ttk.Label(frame_load, text="未加载题库")
        self.file_label.pack(side="left", padx=5)

        format_label = ttk.Label(frame_load, text=f"支持: {self.core.get_supported_formats()}", foreground="gray")
        format_label.pack(side="right", padx=10)

        # 题库列表
        frame_list = ttk.LabelFrame(self.root, text="题目列表", padding=5)
        frame_list.pack(fill="both", expand=True, padx=10, pady=5)

        self.tree = ttk.Treeview(frame_list, columns=("question",), show="headings")
        self.tree.heading("question", text="题目")
        self.tree.column("question", width=650)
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

        # 触发按钮
        frame_trigger = ttk.Frame(self.root)
        frame_trigger.pack(fill="x", padx=10, pady=5)
        ttk.Button(frame_trigger, text="从剪贴板匹配并输出 (F8)", command=self.trigger_output).pack(side="left", padx=5)

        # AI状态
        frame_ai = ttk.LabelFrame(self.root, text="AI状态", padding=5)
        frame_ai.pack(fill="x", padx=10, pady=5)
        self.ai_status_label = ttk.Label(frame_ai, text="AI状态: 未初始化")
        self.ai_status_label.pack(side="left", padx=5)
        ttk.Button(frame_ai, text="测试连接", command=self.test_ai).pack(side="left", padx=5)

        # ========== 打字设置区域 ==========
        frame_typing = ttk.LabelFrame(self.root, text="打字设置", padding=5)
        frame_typing.pack(fill="x", padx=10, pady=5)

        # 速度滑块
        ttk.Label(frame_typing, text="速度 (秒/字):").pack(side="left", padx=5)
        self.speed_var = tk.DoubleVar(value=self.core.typing_speed)
        speed_scale = ttk.Scale(frame_typing, from_=0.01, to=1.0, orient="horizontal",
                        variable=self.speed_var, command=self.on_speed_change)
        speed_scale.pack(side="left", fill="x", expand=True, padx=5)
        self.speed_label = ttk.Label(frame_typing, text=f"{self.core.typing_speed:.2f}s")
        self.speed_label.pack(side="left", padx=5)

        # 随机卡顿复选框
        ttk.Checkbutton(frame_typing, text="随机卡顿", variable=self.random_pause_var,
                command=self.on_random_pause_change).pack(side="left", padx=10)
        
        # 状态栏
        self.status_var = tk.StringVar(value="就绪")
        status_bar = ttk.Label(self.root, textvariable=self.status_var, relief="sunken", anchor="w")
        status_bar.pack(side="bottom", fill="x")

        self.update_ai_status()

    def on_speed_change(self, value):
        """速度滑块改变时调用"""
        speed = float(value)
        self.speed_label.config(text=f"{speed:.2f}s")
        self.core.typing_speed = speed
        config.set("typing.speed", speed)
        config.save()

    def on_random_pause_change(self):
        """随机卡顿复选框改变时调用"""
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
            self.status_var.set("正在测试AI连接...")
            if not self.core.test_ai_connection():
                self.root.after(0, lambda: self.update_ai_status())
                self.root.after(0, lambda: messagebox.showwarning("警告", "AI服务未初始化，请检查配置"))
                return
            
            try:
                result = self.core.ai_service.generate_answer("test")
                if result.startswith("错误"):
                    self.root.after(0, lambda: self.update_ai_status())
                    self.root.after(0, lambda: messagebox.showwarning("警告", f"AI服务连接失败：{result}"))
                else:
                    self.root.after(0, lambda: self.update_ai_status())
                    self.root.after(0, lambda: messagebox.showinfo("成功", "AI服务连接正常！"))
            except Exception as e:
                self.root.after(0, lambda: self.update_ai_status())
                self.root.after(0, lambda: messagebox.showwarning("警告", f"AI服务连接失败：{str(e)}"))
        threading.Thread(target=test, daemon=True).start()

    def update_ai_status(self):
        status = self.core.get_ai_status()
        status_text = f"AI状态: {status.get('status', '未知')}"
        if status.get('provider'):
            status_text += f" ({status['provider']})"
        self.ai_status_label.config(text=status_text)

    # ========== 托盘图标相关 ==========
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

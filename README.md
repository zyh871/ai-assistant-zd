
# 自动化答题助手

一款基于本地知识库的自动化答题工具，支持多种文档格式导入和热键快速调用。

## 功能特性

- **多格式题库支持**：支持加载 .docx、.pdf、.txt、.md、.json 格式的题库文件
- **智能题目匹配**：从剪贴板获取题目文本，模糊匹配题库中的题目
- **自动答案输出**：匹配成功后自动输出答案，无需手动复制粘贴
- **代码格式化输出**：代码答案自动格式化，在遇到 `:` 和 `;` 时自动换行，呈现清晰的代码结构
- **打字速度控制**：可调节字符输入速度，模拟人工打字效果
- **随机卡顿模式**：可选开启随机停顿，使输入更自然
- **AI 智能回退**：未匹配到题目时，可调用本地 Ollama 大模型或云端 ModelScope API 生成答案
- **全局热键**：支持自定义全局快捷键（默认 F8）
- **托盘运行模式**：最小化到系统托盘，后台静默运行

## 环境要求

- Python 3.8+
- Windows 系统
- Ollama 服务（可选，用于本地 AI 回退功能）

## 安装依赖

```bash
pip install -r requirements.txt
```

依赖包包括：
- `python-docx` - Word 文档解析
- `pypdf` - PDF 文档解析
- `pynput` - 全局热键监听
- `pyperclip` - 剪贴板操作
- `pypiwin32` - Windows API 调用

## 题库文件格式

题库文件为 JSON 数组格式，每个元素包含题目和答案：

```json
[
    {
        "question": "Linux如何创建链接？",
        "answer": "软链接：ln -s 源文件 链接名"
    },
    {
        "question": "Python二分查找实现",
        "answer": "def binary_search(arr,target):left=0;right=len(arr)-1;while left<=right:mid=(left+right)//2;if arr[mid]==target:return mid;elif arr[mid]<target:left=mid+1;else:right=mid-1;return -1"
    }
]
```

## 使用方法

### 1. 准备题库

创建或获取题库文件（JSON 格式），确保文件包含 `question` 和 `answer` 字段。

### 2. 运行程序

```bash
python main.py
```

### 3. 加载题库

点击界面上的"加载题库"按钮，选择题库文件。

### 4. 开始答题

- 在目标应用（如答题网页、文档编辑器等）中看到题目
- 将题目复制到剪贴板（Ctrl+C）
- 按下快捷键 F8，系统将自动匹配题目并输出答案
- 代码类答案会自动换行格式化

## 配置说明

编辑 `config.json` 文件：

```json
{
    "input": {
        "hotkey": "f8"
    },
    "typing": {
        "speed": 0.05,
        "random_pause": false
    }
}
```

### 配置项说明

| 配置项 | 说明 | 默认值 |
|--------|------|--------|
| `input.hotkey` | 全局快捷键 | "f8" |
| `typing.speed` | 打字速度（秒/字） | 0.05 |
| `typing.random_pause` | 是否启用随机卡顿 | false |

## 题库格式

### TXT/MD 格式
```
问题1|答案1
问题2|答案2
```

### JSON 格式
```json
[
    {"question": "问题1", "answer": "答案1"},
    {"question": "问题2", "answer": "答案2"}
]
```

### DOCX/PDF 格式
程序会自动识别加粗文字作为题目，普通文字作为答案。

## 进阶用法

### 自定义打字速度

在 GUI 界面中可通过滑块调节答案输出的打字速度。

## 创建开机启动脚本

### 步骤

1. 创建快捷方式，指向：
   ```
   C:\Python313\pythonw.exe "C:\Users\a1731\Desktop\ai-assistant-zd\main.py"
   ```

2. 设置管理员权限：
   - 右键快捷方式 → 属性
   - 点击"高级"按钮
   - 勾选"用管理员身份运行"
   - 确定 → 应用

3. 添加到启动项：
   - 按 Win+R，输入 `shell:startup`
   - 将快捷方式复制到打开的文件夹

## 注意事项

- 确保目标应用获得焦点后再按快捷键
- 题库文件建议使用 UTF-8 编码，避免中文乱码
- 代码答案请使用单行格式（分号分隔），程序会自动格式化输出
- 程序需要管理员权限才能注册全局热键

## 快速开始

1. 编辑 `config.json` 配置文件
2. 运行程序：`python main.py`
3. 在GUI中加载题库文件
4. 按下配置的热键（默认 F8）触发答题

## 项目结构

```
ai-assistant-zd/
├── main.py              # 程序入口
├── config.py            # 配置管理类
├── config.json          # 配置文件
├── core.py              # 核心答题逻辑
├── document_parser.py   # 多格式文档解析器
├── gui.py               # 图形界面
├── input_handler.py     # 全局热键管理
├── unicode_input.py     # Unicode 输入模拟
├── utils.py             # 工具函数
└── requirements.txt     # Python 依赖
```

## 常见问题

**Q: 热键无法触发？**
A: 确保以管理员权限运行程序，并检查 config.json 中热键配置是否正确。

**Q: 题库加载失败？**
A: 检查文件格式是否符合要求，编码是否为 UTF-8。

**Q: Ollama 连接失败？**
A: 确保 Ollama 服务已启动，base_url 配置正确。

## 技术栈

- Python 3.x
- Tkinter（GUI）
- FastAPI + Uvicorn（API 服务）
- Pyperclip（剪贴板）
- PyAutoGUI（自动化）
- Pystray（系统托盘）
- python-docx、pypdf（文档解析）

## 许可证

本项目仅供个人学习交流使用。

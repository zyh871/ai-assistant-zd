

# 自动化答题助手

一款基于本地知识库的自动化答题工具，支持多种文档格式导入和热键快速调用。

## 功能特性

- **多格式题库支持**：支持 .docx、.pdf、.txt、.md、.json 等常见格式
- **热键快捷操作**：按配置的热键从剪贴板获取内容，自动匹配题目并输入答案
- **模糊匹配算法**：内置模糊匹配算法，相似题目也能准确识别
- **AI 智能回退**：未匹配到题目时，可调用本地 Ollama 大模型生成答案
- **系统托盘运行**：支持最小化到系统托盘，后台稳定运行

## 环境要求

- Python 3.8+
- Windows 系统
- Ollama 服务（可选，用于 AI 回退功能）

## 安装依赖

```bash
pip install -r requirements.txt
```

依赖包包括：
- `python-docx` - Word 文档解析
- `PyPDF2` - PDF 文档解析
- `pynput` - 全局热键监听
- `pyperclip` - 剪贴板操作
- `pypiwin32` - Windows API 调用

## 快速开始

1. 编辑 `config.json` 配置文件
2. 运行程序：`python main.py`
3. 在GUI中加载题库文件
4. 按下配置的热键（默认 F8）触发答题

## 配置说明

编辑项目根目录下的 `config.json` 文件：

```json
{
    "ai": {
        "provider": "ollama",
        "ollama": {
            "base_url": "http://localhost:11434",
            "model": "qwen3:4b",
            "temperature": 0.1
        }
    },
    "input": {
        "hotkey": "f8"
    },
    "knowledge_base": {
        "fallback_to_ai": true
    }
}
```

### 配置项说明

| 配置项 | 说明 |
|--------|------|
| `ai.provider` | AI 提供商，目前支持 "ollama" |
| `ai.ollama.base_url` | Ollama 服务地址 |
| `ai.ollama.model` | 使用的模型名称 |
| `ai.ollama.temperature` | 生成温度，值越小越确定性 |
| `input.hotkey` | 触发答题的热键，如 "f8"、"ctrl+shift+a" |
| `knowledge_base.fallback_to_ai` | 未匹配时是否调用 AI 生成答案 |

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

### 创建开机自启脚本

1. 创建快捷方式指向 `pythonw.exe "完整路径\main.py"`
2. 设置快捷方式以管理员身份运行
3. 右键快捷方式 → 属性 → 快捷方式 → 高级 → 勾选"用管理员身份运行"

### 自定义打字速度

在 GUI 界面中可通过滑块调节答案输出的打字速度。

## 项目结构

```
ai-assistant-zd/
├── main.py              # 程序入口
├── config.py            # 配置管理类
├── config.json          # 配置文件
├── core.py              # 核心答题逻辑
├── document_parser.py   # 多格式文档解析器
├── gui.py               # 图形界面
├── input_handler.py    # 全局热键管理
├── unicode_input.py    # Unicode 输入模拟
├── utils.py             # 工具函数
└── requirements.txt    # Python 依赖
```

## 常见问题

**Q: 热键无法触发？**
A: 确保以管理员权限运行程序，并检查 config.json 中热键配置是否正确。

**Q: 题库加载失败？**
A: 检查文件格式是否符合要求，编码是否为 UTF-8。

**Q: Ollama 连接失败？**
A: 确保 Ollama 服务已启动，base_url 配置正确。

## 许可证

本项目仅供个人学习交流使用。
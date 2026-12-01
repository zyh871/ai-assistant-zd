
# 自动化答题助手

一款基于本地知识库的自动化答题工具，支持多种文档格式导入和热键快速调用。

## 功能特性

- **双AI提供者支持**：支持 Ollama 本地模型（离线运行）和 ModelScope 云端 API（在线运行）
- **智能提供者切换**：可在界面中一键切换本地/云端模型，配置持久化保存
- **多格式题库支持**：支持加载 .docx、.txt、.md、.json 格式的题库文件
- **智能题目匹配**：从剪贴板获取题目文本，模糊匹配题库中的题目
- **自动答案输出**：匹配成功后自动输出答案，无需手动复制粘贴
- **代码格式化输出**：代码答案自动格式化，在遇到 `:` 和 `;` 时自动换行，呈现清晰的代码结构
- **打字速度控制**：可调节字符输入速度，模拟人工打字效果
- **随机卡顿模式**：可选开启随机停顿，使输入更自然
- **AI 智能回退**：未匹配到题目时，可调用本地 Ollama 大模型或云端 ModelScope API 生成答案
- **全局热键**：支持自定义全局快捷键（默认 F8）
- **托盘运行模式**：最小化到系统托盘，后台静默运行
- **本地模型自动检测**：启动时自动扫描指定目录下的 Ollama 模型文件
- **模型动态加载**：支持加载/卸载/切换不同的本地模型
- **离线运行**：使用 Ollama 本地模型时完全离线运行，无需网络连接

## AI提供者说明

### Ollama 本地模型（默认）

- 完全离线运行，无网络依赖
- 支持自定义模型目录
- 自动检测本地模型文件
- 动态加载/卸载/切换模型

**配置要求：**
1. 安装 Ollama（[https://ollama.com](https://ollama.com)）
2. 启动 Ollama 服务：`ollama serve`
3. 在 `config.json` 中设置模型目录：
   ```json
   "ollama": {
       "enabled": true,
       "host": "127.0.0.1",
       "port": 11434,
       "model_directory": "D:\\path\\to\\ollama_models",
       "active_model": "qwen3:4b"
   }
   ```

### ModelScope 云端 API

- 需要网络连接
- 使用 ModelScope 平台 API
- 高准确率，支持复杂问题

**配置要求：**
1. 注册 ModelScope 账号
2. 获取 API Key
3. 在 `config.json` 中配置：
   ```json
   "ai": {
       "enabled": true,
       "api_key": "your_api_key",
       "model": "Qwen/Qwen3.5-35B-A3B"
   }
   ```

### 提供者切换

在程序界面的"AI 模型提供者"面板中：
- 选择"本地模型 (Ollama)"或"云端API (ModelScope)"
- 点击"切换提供者"按钮
- 切换状态会自动保存，下次启动时恢复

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
- `keyboard` - 全局热键监听
- `pyperclip` - 剪贴板操作
- `pywin32` - Windows API 调用
- `openai` - ModelScope 云端 API（兼容 OpenAI SDK）
- `fastapi`/`uvicorn`/`pydantic` - RESTful API 服务
- `onnxruntime`/`tokenizers`/`numpy` - 语义检索（本地 embedding）

### 语义检索模型（可选）

语义召回需要本地 embedding 模型，首次使用前下载一次（约 24MB），之后完全离线：

```bash
mkdir -p models/bge-small-zh-v1.5
cd models/bge-small-zh-v1.5

curl -L -o model_int8.onnx \
  "https://modelscope.cn/api/v1/models/Xenova/bge-small-zh-v1.5/repo?Revision=master&FilePath=onnx/model_int8.onnx"
curl -L -o tokenizer.json \
  "https://modelscope.cn/api/v1/models/Xenova/bge-small-zh-v1.5/repo?Revision=master&FilePath=tokenizer.json"
curl -L -o config.json \
  "https://modelscope.cn/api/v1/models/Xenova/bge-small-zh-v1.5/repo?Revision=master&FilePath=config.json"
```

模型缺失或依赖未安装时会自动回退到字面匹配，不影响程序启动。

验证索引与召回效果：

```bash
python -m semantic.evaluate           # 有缓存则复用
python -m semantic.evaluate --rebuild # 强制重建
```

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

### 1. 安装依赖

```bash
pip install -r requirements.txt
```

### 2. 运行程序

```bash
python main.py
```

### 3. 配置 AI 提供者

启动后在"AI 模型提供者"面板中：
- 选择本地模型或云端 API
- 点击"切换提供者"
- 如使用 Ollama，在"Ollama 本地模型"面板中加载模型

### 4. 加载题库

点击界面上的"加载题库"按钮，选择题库文件。

### 5. 开始答题

- 在目标应用（如答题网页、文档编辑器等）中看到题目
- 将题目复制到剪贴板（Ctrl+C）
- 按下快捷键 F8，系统将自动匹配题目并输出答案
- 代码类答案会自动换行格式化

## RESTful API 服务

程序提供 HTTP API 接口，支持远程调用：

### 启动服务

```bash
python ollama_server.py
```

服务默认运行在 `http://localhost:8000`，访问 `http://localhost:8000/docs` 查看完整 API 文档。

### API 端点

| 方法 | 路径 | 功能 |
|------|------|------|
| GET | `/api/ollama/status` | 查询服务状态 |
| GET | `/api/ollama/models` | 查询本地模型列表 |
| POST | `/api/ollama/models/load` | 加载指定模型 |
| POST | `/api/ollama/models/unload` | 卸载指定模型 |
| POST | `/api/ollama/models/switch` | 切换模型 |
| POST | `/api/ollama/generate` | 文本生成推理 |
| POST | `/api/ollama/chat` | 多轮对话推理 |

### 使用示例

```
import requests

# 加载模型
response = requests.post("http://localhost:8000/api/ollama/models/load", json={
    "model": "qwen3:4b"
})

# 生成回答
response = requests.post("http://localhost:8000/api/ollama/generate", json={
    "prompt": "你好",
    "model": "qwen3:4b",
    "stream": False
})
answer = response.json()["data"]["response"]
```

## 配置说明

首次使用先复制示例配置：

```bash
cp config.example.json config.json
```

`config.json` 含本地路径与 API Key，已被 `.gitignore` 排除，不会进入版本库；在界面里修改设置后程序会自动写回。

编辑 `config.json` 文件：

```json
{
    "active_provider": "ollama",
    "ollama": {
        "enabled": true,
        "host": "127.0.0.1",
        "port": 11434,
        "timeout": 60,
        "model_directory": "",
        "active_model": "",
        "default_model": ""
    },
    "ai": {
        "enabled": true,
        "api_key": "",
        "model": "Qwen/Qwen3.5-35B-A3B",
        "timeout": 30,
        "max_retries": 3,
        "retry_delay": 2
    },
    "input": {
        "hotkey": "f8"
    },
    "knowledge_base": {
        "fallback_to_ai": true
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
| `active_provider` | 当前AI提供者（"ollama"或"modelscope"） | "ollama" |
| `ollama.enabled` | 启用 Ollama 本地模型 | true |
| `ollama.host` | Ollama 服务地址 | "127.0.0.1" |
| `ollama.port` | Ollama 服务端口 | 11434 |
| `ollama.model_directory` | 本地模型存储目录 | "" |
| `ollama.active_model` | 当前活动模型名 | "" |
| `ai.enabled` | 启用 ModelScope API | true |
| `ai.api_key` | ModelScope API 密钥 | "" |
| `ai.model` | ModelScope 模型名称 | "Qwen/Qwen3.5-35B-A3B" |
| `input.hotkey` | 全局快捷键 | "f8" |
| `typing.speed` | 打字速度（秒/字） | 0.5 |
| `typing.random_pause` | 是否启用随机卡顿 | false |
| `knowledge_base.fallback_to_ai` | 题库未匹配时使用AI回答 | true |
| `retrieval.mode` | `semantic` 语义检索 / `fuzzy` 字面匹配 | "semantic" |
| `retrieval.t_high` | 自动作答阈值（低于此值转候选确认） | 0.74 |
| `retrieval.t_low` | 低于该值判未命中 | 0.6 |
| `retrieval.hybrid` | 是否启用 BM25 混合（实测负收益，默认关） | false |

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

### DOCX 格式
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

- **本地模型使用**：确保 Ollama 服务已启动（`ollama serve`），且模型已加载
- **无网络环境**：使用 Ollama 本地模型可完全离线运行
- **确保目标应用获得焦点后再按快捷键**
- 题库文件建议使用 UTF-8 编码，避免中文乱码
- 代码答案请使用单行格式（分号分隔），程序会自动格式化输出
- 程序需要管理员权限才能注册全局热键
- Windows 防火墙可能阻止 Ollama 连接，请放行

## 快速开始

1. 编辑 `config.json` 配置文件
2. 运行程序：`python main.py`
3. 在GUI中加载题库文件
4. 按下配置的热键（默认 F8）触发答题

## 项目结构

```
ai-assistant-zd/
├── main.py              # 程序入口
├── core.py              # 核心答题逻辑
├── gui.py               # 图形界面
├── ollama_api.py        # Ollama API 客户端
├── ollama_server.py     # Ollama RESTful API 服务
├── ai_service.py        # ModelScope AI 服务
├── unicode_input.py     # 键盘输入模拟
├── input_handler.py     # 全局热键处理
├── document_parser.py   # 题库文件解析
├── config.py            # 配置管理
├── config.json          # 配置文件
├── utils.py             # 工具函数
├── OLLAMA_API.md        # Ollama API 文档
└── requirements.txt     # 依赖列表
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
- Pydantic（数据验证）
- Requests（HTTP 客户端）
- Pyperclip（剪贴板）
- Pystray（系统托盘）
- python-docx（文档解析）
- OpenAI SDK（ModelScope 云端 API）
- ctypes SendInput（键盘输入模拟）

## 许可证

本项目仅供个人学习交流使用。

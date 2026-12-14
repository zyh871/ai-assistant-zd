# 自动化答题助手

一款基于本地知识库的自动化答题工具，支持多种文档格式导入和热键快速调用。答案优先来自你自己的题库，未命中时才回退到本地或云端大模型。

## 功能特性

- **本地语义检索**：24MB 本地 embedding 模型（ONNX CPU 推理），无需 torch、无需联网即可理解自然改述
- **分层检索与置信分档**：精确匹配 → 语义召回（`answer`/`confirm`/`miss` 三档）→ 字面兜底 → AI 兜底
- **候选确认窗**：中置信时可选题库答案；题库没有对应题目时可直接让 AI 回答
- **双 AI 提供者支持**：Ollama 本地模型（离线运行）和 ModelScope 云端 API（在线运行）
- **智能提供者切换**：可在界面中一键切换本地/云端模型，配置持久化保存
- **多格式题库支持**：支持加载 .docx、.txt、.md、.json 格式的题库文件
- **自动答案输出**：匹配成功后自动输出答案，无需手动复制粘贴
- **代码格式化输出**：代码答案自动格式化，在遇到 `:` 和 `;` 时自动换行，呈现清晰的代码结构
- **打字速度控制**：可调节字符输入速度，模拟人工打字效果
- **随机卡顿模式**：可选开启随机停顿，使输入更自然
- **AI 智能回退**：未匹配到题目时，可调用本地 Ollama 大模型或云端 ModelScope API 生成答案
- **全局热键**：支持自定义全局快捷键（默认 F8）
- **托盘运行模式**：最小化到系统托盘，后台静默运行
- **本地模型自动检测**：启动时自动扫描指定目录下的 Ollama 模型文件
- **模型动态加载**：支持加载/卸载/切换不同的本地模型
- **RESTful API**：FastAPI 提供模型管理与推理端点

## 架构说明

```
main.py（程序入口）
  └── gui.py            Tkinter 界面 + 系统托盘（pystray）
        └── core.py     核心调度：题库加载 / 检索编排 / 输出流程
              ├── document_parser.py    多格式题库解析（策略模式）
              ├── semantic/             本地语义检索（可选）
              │     ├── embedder.py     ONNX embedding，CLS pooling + L2 归一化
              │     ├── index.py        多向量索引 + 原子缓存 + 余弦检索
              │     ├── retriever.py    answer / confirm / miss 三档决策
              │     └── evaluate.py     可复跑的检索评估脚本
              ├── input_handler.py      全局热键（keyboard）
              └── unicode_input.py      Windows SendInput 逐字输出
```

检索决策链：

```
F8
 ├─ 语义索引就绪
 │    ├─ answer  → 直接输出题库答案（不调用 AI）
 │    ├─ confirm → AI 兜底开启时调用模型；关闭时弹候选窗供用户确认
 │    └─ miss    → 字面匹配兜底 → AI 兜底
 └─ 索引未就绪 / mode=fuzzy → 完全保持字面匹配行为；未命中时按设置调用 AI
```

`knowledge_base.fallback_to_ai` 开启时，语义检索未命中或无法可靠确认时由当前 AI 提供者生成答案；关闭时，中置信结果改由候选窗口等待人工选择。

## 环境要求

- Python 3.8+
- Windows 系统（全局热键与键盘输入模拟依赖 Windows API，需管理员权限）
- Ollama 服务（可选，用于本地 AI 回退功能）

## 快速开始

```bash
# 1. 安装依赖
pip install -r requirements.txt

# 2.（可选）下载语义检索模型，约 24MB，之后完全离线
python scripts/download_model.py

# 3. 首次运行会自动生成 config.json（从 config.example.json 复制）
python main.py

# 4. 在 GUI 中加载题库文件（可用 data/sample_bank.json 试用）
# 5. 复制题目到剪贴板，在目标窗口按 F8 触发输出
```

验证检索效果（用仓库自带样本题库，无需自备数据）：

```bash
python -m semantic.evaluate           # 有缓存则复用
python -m semantic.evaluate --rebuild # 强制重建索引
python -m semantic.evaluate --bank 你的题库.json --cases 你的用例.json
```

> 说明：`data/sample_bank.json` 是样例题库，用于验证链路；原文报告中的命中率来自另一份 223 条题库，两者数字不同属正常。阈值需按自己的题库重新校准。

配置文件 `config.json` 首次运行自动生成；含本地路径与 API Key，已被 `.gitignore` 排除，不会进入版本库。在界面里修改设置后程序会自动写回。需要重置时删除该文件即可重新生成。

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
- `onnxruntime`/`tokenizers`/`numpy` - 语义检索（本地 embedding，无需 torch）

### 语义检索模型（可选）

语义召回需要本地 embedding 模型（bge-small-zh-v1.5 int8 ONNX，约 24MB）。推荐用脚本下载，只依赖标准库：

```bash
python scripts/download_model.py
# 强制重新下载：python scripts/download_model.py --force
```

模型缺失或依赖未安装时会自动回退到字面匹配，不影响程序启动，并在日志中提示下载命令。也可手动从 [ModelScope 模型页](https://modelscope.cn/models/Xenova/bge-small-zh-v1.5/files) 下载 `model_int8.onnx`、`tokenizer.json`、`config.json` 三个文件到 `models/bge-small-zh-v1.5/`。

## AI 提供者说明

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
       "active_model": "qwen3.5:4b",
       "default_model": "qwen3.5:4b"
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

## 题库文件格式

### JSON 格式

```json
[
    {
        "question": "Linux如何创建链接？",
        "answer": "软链接：ln -s 源文件 链接名",
        "aliases": ["怎样创建软链接", "ln -s 用法"]
    }
]
```

`aliases`（可选）用于同一知识点的多种问法，会被一并编码进语义索引，提升改述问法的召回率。

### TXT / MD 格式
```
问题1|答案1
问题2|答案2
```

### DOCX 格式
程序会自动识别加粗文字作为题目，普通文字作为答案。

## 进阶用法

### 自定义打字速度

在 GUI 界面中可通过滑块调节答案输出的打字速度；`config.json` 中 `typing.speed`（秒/字）与 `typing.random_pause` 控制字符速度与随机停顿。

### 检索模式与阈值

`config.json` 的 `retrieval` 段：

| 配置项 | 说明 | 默认值 |
|--------|------|--------|
| `retrieval.mode` | `semantic` 语义检索 / `fuzzy` 字面匹配 | `semantic` |
| `retrieval.t_high` | 自动作答阈值（低于此值转候选确认） | `0.74` |
| `retrieval.t_low` | 低于该值判未命中 | `0.6` |
| `retrieval.margin` | top1 与 top2 的最小分差 | `0.13` |
| `retrieval.hybrid` | BM25 混合（特定题库实测负收益，默认关） | `false` |

阈值基于特定题库校准，换题库后建议用 `--cases` 跑评估重新确定。

### RESTful API 服务

```bash
python ollama_server.py
```

服务默认运行在 `http://localhost:8000`，访问 `http://localhost:8000/docs` 查看完整 API 文档。主要端点：`/api/ollama/status`、`/api/ollama/models`、`/api/ollama/generate`、`/api/ollama/chat`。

### 创建开机启动脚本

1. 创建快捷方式，目标填写 Python 解释器与脚本绝对路径，例如：
   ```
   "C:\Path\To\Python\pythonw.exe" "C:\Path\To\ai-assistant-zd\main.py"
   ```
   把 `C:\Path\To\Python` 换成你本机 Python 安装目录，第二个路径换成项目实际位置。
2. 右键快捷方式 → 属性 → 高级 → 勾选"用管理员身份运行"。
3. 按 Win+R 输入 `shell:startup`，把快捷方式复制进去。

## 打包为 Windows 可执行文件

项目提供 PyInstaller one-folder 打包脚本（不打包成单文件，避免 24MB 模型内嵌导致启动慢和杀毒误报）：

```bash
pip install pyinstaller
build.bat
```

产物在 `dist/ai-assistant-zd/`，`models/` 与 `data/` 会一并复制。打包脚本只生成一次文件，日常开发直接用 `python main.py` 即可。

## 项目结构

```
ai-assistant-zd/
├── main.py                  # 程序入口
├── core.py                  # 核心答题逻辑与检索编排
├── gui.py                   # 图形界面
├── semantic/                # 本地语义检索模块
├── scripts/download_model.py# 模型下载脚本
├── data/sample_bank.json    # 样本题库（40 条）
├── ollama_api.py            # Ollama API 客户端
├── ollama_server.py         # Ollama RESTful API 服务
├── ai_service.py            # ModelScope AI 服务
├── unicode_input.py         # 键盘输入模拟
├── input_handler.py         # 全局热键处理
├── document_parser.py       # 题库文件解析
├── config.py                # 配置管理
├── config.example.json      # 配置模板（首次运行自动复制）
├── config.json              # 本地配置（自动生成，不入库）
├── utils.py                 # 工具函数
├── docs/                    # 设计与实施文档
├── OLLAMA_API.md            # Ollama API 文档
└── requirements.txt         # 依赖列表
```

## 常见问题

**Q: 热键无法触发？**
A: 确保以管理员权限运行程序，并检查 `config.json` 中热键配置是否正确。全局热键注册需要管理员权限。

**Q: 语义检索没生效 / 日志提示模型缺失？**
A: 运行 `python scripts/download_model.py` 下载模型；或在 `config.json` 把 `retrieval.mode` 改为 `fuzzy` 退回字面匹配。

**Q: 题库加载失败？**
A: 检查文件格式是否符合要求，编码是否为 UTF-8。

**Q: Ollama 连接失败？**
A: 确保 Ollama 服务已启动（`ollama serve`），host/port 配置正确。

**Q: 评估脚本报找不到题库？**
A: 默认用 `data/sample_bank.json`；换成自己的题库用 `--bank 路径` 指定。

**Q: 检索命中率不如预期？**
A: 阈值是按特定题库校准的，用自己的题库需跑 `python -m semantic.evaluate --bank 你的题库.json` 重新校准 `t_high`/`t_low`/`margin`。

## 技术栈

- Python 3.x
- Tkinter（GUI）
- ONNX Runtime + tokenizers（本地 embedding，无需 torch）
- FastAPI + Uvicorn（API 服务）
- Pydantic（数据验证）
- Requests（HTTP 客户端）
- Pyperclip（剪贴板）
- Pystray（系统托盘）
- python-docx（文档解析）
- OpenAI SDK（ModelScope 云端 API）
- ctypes SendInput（键盘输入模拟）

## 许可证

本项目采用 [Apache License 2.0](LICENSE) 开源。

请确保你的使用方式符合所在地区的法律法规及平台规则；项目不对使用后果承担责任。

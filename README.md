# 自动化答题助手 v2.0

## 功能特点

### 1. 多格式题库支持
- **Word文档 (.docx)** - 支持标题样式、加粗文本、编号列表
- **PDF文件 (.pdf)** - 自动提取文本内容
- **文本文件 (.txt, .md)** - 支持Markdown和纯文本
- **JSON文件 (.json)** - 支持结构化题库数据

### 2. 本地AI集成
- 支持Ollama本地大语言模型
- 题库未匹配时自动使用AI生成答案
- 离线可用，保护隐私

### 3. 优化的输入触发
- **热键触发** - 避免鼠标监听冲突（默认F8）
- **鼠标轮询** - Windows平台使用状态轮询，避免全局钩子冲突
- **区域过滤** - 仅在指定屏幕区域触发

### 4. 增强的打字功能
- 可调节的打字延迟
- 剪贴板输入模式（更快更稳定）
- 标点符号额外延迟

## 安装

```bash
pip install -r requirements.txt
```

### 可选依赖
- **PyMuPDF** (更好的PDF支持): `pip install pymupdf`

## 使用方法

### 1. 基础使用
```bash
python main.py
```

### 2. 准备题库

- **JSON格式**: `[{"question": "题目", "answer": "答案"}, ...]`

### 3. 配置AI（可选）
1. 安装 [Ollama]
2. 下载模型
3. 启动Ollama服务
4. 在应用中选择"题库未匹配时使用AI"

### 4. 触发方式设置
- **热键模式**: 按F8（可自定义）输出答案
- **鼠标轮询**: 避免与游戏/其他应用冲突
- **区域过滤**: 仅在特定区域触发

## 配置说明

配置文件 `config.json` 包含以下选项:

```json
{
  "ai": {
    "provider": "ollama",
    "ollama": {
      "base_url": "http://localhost:11434",
      "model": "qwen3:4b", // 请根据实际下载的模型名称修改
      "temperature": 0.1
    }
  },
  "input": {
    "mode": "hotkey",
    "hotkey": "f8",
    "mouse_button": "left",
    "enable_area_filter": false
  },
  "typing": {
    "min_delay": 0.05,
    "max_delay": 0.2,
    "use_clipboard": false
  },
  "knowledge_base": {
    "fallback_to_ai": true
  }
}
```

## 注意事项

1. 鼠标监听是全局的，请注意避免在其他软件中误触
2. 答案输出会模拟键盘输入，请确保光标处于可输入位置
3. 使用热键模式可以避免与游戏或其他应用的冲突
4. AI功能需要Ollama服务运行在后台，默认端口为11434
# 自动化答题助手 (精简版)

## 功能

- 加载多种格式的题库（.docx, .pdf, .txt, .md, .json）
- 按 F8 热键，从剪贴板获取内容，模糊匹配题目并输出答案
- 若未匹配到题目且启用了 AI 回退，则使用本地 Ollama 生成答案

## 使用
- 运行 `python main.py`

## 配置

编辑 `config.json`：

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
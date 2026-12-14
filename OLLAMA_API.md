# Ollama 本地模型交互 API 文档

本文档描述 `ollama_api.py` 模块提供的 RESTful API 接口，用于与本地 Ollama 服务（默认端口 11434）进行交互。

---

## 1. 初始化与配置

### 1.1 客户端初始化
创建 `OllamaClient` 实例时，会自动检测 Ollama 服务版本以确定兼容的端点。

```python
from ollama_api import OllamaClient

# 默认配置 (localhost:11434)
client = OllamaClient()

# 自定义主机与超时
client = OllamaClient(host="192.168.1.100", port=11435, timeout=90)
```

### 1.2 配置文件集成
通过 `config.json` 管理 Ollama 参数：

```json
{
  "ollama": {
    "enabled": true,
    "host": "localhost",
    "port": 11434,
    "timeout": 60,
    "default_model": "qwen3.5:4b"
  }
}
```

---

## 2. 核心 API 端点

### 2.1 查询模型列表
**GET** `/api/tags`

获取本地已安装的所有模型信息。

```python
models = client.list_models()
print(f"可用模型数量: {len(models)}")
for model in models:
    print(f"- {model['name']}")
```

### 2.2 加载模型到内存
**POST** `/api/load` (新版本) 或 通过 `/api/generate` 兼容旧版本

将模型预加载到内存中以加速推理。

```python
# 加载指定模型
result = client.load_model("qwen3.5:4b")
# 返回: {"status": "successfully loaded"}
```

### 2.3 模型推理 (Generate)
**POST** `/api/generate`

基于给定 Prompt 生成文本，适合单轮任务。

```python
# 同步调用
response = client.generate(
    prompt="请解释一下什么是量子计算",
    model="qwen3.5:4b",
    options={"temperature": 0.3, "num_predict": 128},
    system="你是一位专业的物理学教授",
    think=False
)
print(response["response"])

# 流式调用 (适用于长文本生成)
for chunk in client.generate(
    prompt="写一首关春的诗",
    model="qwen3.5:4b",
    stream=True,
    think=False
):
    print(chunk)  # 每个 chunk 为一个 JSON 字符串
```

### 2.4 模型推理 (Chat)
**POST** `/api/chat`

多轮对话接口，支持上下文历史。

```python
messages = [
    {"role": "system", "content": "你是一个代码助手"},
    {"role": "user", "content": "写一个 Python 快速排序函数"}
]

response = client.chat(
    messages=messages,
    model="qwen3.5:4b",
    format="json",  # 可选: 强制 JSON 输出格式
    think=False
)
print(response["message"]["content"])
```

### 2.5 卸载模型
**POST** 通过 `keep_alive=0` 参数实现

从内存中卸载指定模型以释放显存。

```python
client.unload_model("qwen3.5:4b")
```

---

## 3. 错误处理机制

所有方法均会抛出 `OllamaClientError` 异常，包含具体的中文错误信息：

| 错误类型 | 示例消息 | 触发场景 |
| --- | --- | --- |
| 连接错误 | `连接失败: 无法连接到 Ollama 服务` | Ollama 服务未启动或地址错误 |
| 超时错误 | `请求超时: 超过 60 秒未响应` | 推理时间过长 |
| 参数错误 | `model_name 必须是非空字符串` | 传入非法参数 |
| HTTP 错误 | `请求失败 [404]: model not found` | 模型不存在或端点错误 |

**推荐使用方式：**
```python
try:
    response = client.generate(prompt="Hello", model="qwen3.5:4b")
    print(response["response"])
except OllamaClientError as e:
    print(f"Ollama 服务异常: {e}")
except ValueError as e:
    print(f"参数错误: {e}")
```

---

## 4. 参数说明

### Generate / Chat 通用参数
| 参数名 | 类型 | 必填 | 描述 |
| --- | --- | --- | --- |
| `prompt` / `messages` | str / list | 是 | 输入内容 |
| `model` | str | 否 | 模型名称，默认使用初始化配置 |
| `stream` | bool | 否 | 是否开启流式响应 (默认 False) |
| `options` | dict | 否 | 模型选项 (temperature, num_predict 等) |
| `system` | str | 否 | 系统提示词 (仅 Generate) |
| `format` | str | 否 | 输出格式 (`json`) |
| `think` | bool | 否 | 控制模型是否返回思考内容 (例如设为 `False` 以直接获取答案) |
| `keep_alive` | int/str | 否 | 模型在内存中存活时间 (默认 5分钟) |

---

## 5. 日志记录

模块内置 Python 标准日志记录器 `OllamaAPI`：
- **DEBUG**: 记录详细的请求 URL、Payload 和响应状态码
- **INFO**: 记录关键操作（如加载/卸载模型、获取模型列表数量）
- **WARNING**: 版本检测失败等非致命错误
- **ERROR**: 加载/卸载模型过程中的错误

如需开启 DEBUG 日志：
```python
import logging
logging.getLogger("OllamaAPI").setLevel(logging.DEBUG)
```

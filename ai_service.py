"""
本地AI服务模块 - 支持Ollama和其他本地大语言模型
"""
import requests
import json
import time
from abc import ABC, abstractmethod

class LLMProvider(ABC):
    """大语言模型提供商抽象基类"""

    @abstractmethod
    def generate(self, prompt: str, context: str = "") -> str:
        """生成回答"""
        pass

    @abstractmethod
    def is_available(self) -> bool:
        """检查服务是否可用"""
        pass

    @abstractmethod
    def get_name(self) -> str:
        """获取提供商名称"""
        pass


class OllamaProvider(LLMProvider):
    """Ollama本地大语言模型提供商"""

    def __init__(self, base_url="http://localhost:11434", model="qwen3:4b", temperature=0.1):
        self.base_url = base_url.rstrip('/')
        self.model = model
        self.temperature = temperature

    def generate(self, prompt: str, context: str = "") -> str:
        """使用Ollama生成回答"""
        try:
            # 构建完整的提示词
            full_prompt = self._build_prompt(prompt, context)

            url = f"{self.base_url}/api/generate"
            payload = {
                "model": self.model,
                "prompt": full_prompt,
                "temperature": self.temperature,
                "stream": False
            }

            response = requests.post(url, json=payload, timeout=120)
            if response.status_code == 200:
                result = response.json()
                return result.get('response', '').strip()
            else:
                return f"错误: {response.status_code} - {response.text}"

        except requests.exceptions.ConnectionError:
            return "错误: 无法连接到Ollama服务，请确保Ollama已启动"
        except requests.exceptions.Timeout:
            return "错误: 请求超时，请检查模型是否正在下载"
        except Exception as e:
            return f"错误: {str(e)}"

    def _build_prompt(self, question: str, context: str) -> str:
        """构建提示词"""
        if context:
            return f"""基于以下参考资料回答问题。如果资料中没有相关信息，请根据你的知识回答。

参考资料：
{context}

问题：{question}

回答："""
        else:
            return f"""你是一个专业的答题助手。请直接给出问题的准确答案，简明扼要。

问题：{question}

回答："""

    def is_available(self) -> bool:
        """检查Ollama服务是否可用"""
        try:
            url = f"{self.base_url}/api/tags"
            response = requests.get(url, timeout=5)
            return response.status_code == 200
        except:
            return False

    def get_name(self) -> str:
        """获取提供商名称"""
        return f"Ollama ({self.model})"


class LocalAI:
    """本地AI管理器"""

    def __init__(self):
        self.provider = None

    def initialize(self, provider_type="ollama", **kwargs):
        """初始化AI提供商"""
        if provider_type == "ollama":
            self.provider = OllamaProvider(
                base_url=kwargs.get("base_url", "http://localhost:11434"),
                model=kwargs.get("model", "qwen3:4b"),
                temperature=kwargs.get("temperature", 0.1)
            )
        # 可以扩展支持其他提供商

    def generate_answer(self, question: str, context: str = "") -> str:
        """生成答案"""
        if not self.is_ready():
            return "AI服务未启用或不可用"
        return self.provider.generate(question, context)

    def is_ready(self) -> bool:
        """检查是否就绪"""
        return self.provider is not None and self.provider.is_available()

    def get_status(self) -> dict:
        """获取状态信息"""
        if not self.provider:
            return {"enabled": False, "status": "未初始化"}

        available = self.provider.is_available()
        return {
            "enabled": available,
            "provider": self.provider.get_name() if available else "未知",
            "status": "就绪" if available else "不可用"
        }
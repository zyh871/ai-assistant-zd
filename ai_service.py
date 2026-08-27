from openai import OpenAI
import time
import logging

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = "你是答题助手。用正式、书面、简洁的语言直接回答问题，答案控制在三句话以内。禁止使用任何格式符号（包括星号、井号、列表符、序号、括号、引号等），禁止换行，只输出纯文字答案。"

class ModelScopeAI:
    def __init__(self):
        self.client = None
        self.api_key = None
        self.model = "Qwen/Qwen3.5-35B-A3B"
        self.enabled = False
        self.timeout = 30
        self.max_retries = 3
        self.retry_delay = 2

    def initialize(self, api_key, model="Qwen/Qwen3.5-35B-A3B", timeout=30, max_retries=3, retry_delay=2):
        self.api_key = api_key
        self.model = model
        self.timeout = timeout
        self.max_retries = max_retries
        self.retry_delay = retry_delay
        try:
            self.client = OpenAI(
                api_key=api_key,
                base_url="https://api-inference.modelscope.cn/v1/",
                timeout=timeout
            )
            self.enabled = True
        except Exception as e:
            logger.error(f"初始化失败: {e}")
            self.enabled = False

    def generate_answer(self, question, context=""):
        if not self.enabled or not self.client:
            raise RuntimeError("AI服务未启用")

        try:
            if context:
                user_message = f"""基于以下参考资料回答问题。如果资料中没有相关信息，请根据你的知识回答。

参考资料：
{context}

问题：{question}"""
            else:
                user_message = f"""回答问题：{question}"""

            last_error = None
            for attempt in range(self.max_retries):
                try:
                    response = self.client.chat.completions.create(
                        model=self.model,
                        messages=[
                            {
                                "role": "system",
                                "content": SYSTEM_PROMPT
                            },
                            {
                                "role": "user",
                                "content": user_message
                            }
                        ],
                        stream=False,
                        max_tokens=128,
                        temperature=0.2,
                        timeout=self.timeout
                    )
                    return response.choices[0].message.content.strip()
                except Exception as e:
                    last_error = e
                    if attempt < self.max_retries - 1:
                        time.sleep(self.retry_delay * (attempt + 1))

            raise RuntimeError(f"ModelScope API 调用失败: {str(last_error)}")

        except RuntimeError:
            raise
        except Exception as e:
            raise RuntimeError(f"ModelScope API 异常: {str(e)}") from e

    def is_ready(self):
        return self.enabled and self.client is not None

    def get_status(self):
        if not self.enabled:
            return {"enabled": False, "status": "未初始化"}
        if not self.client:
            return {"enabled": False, "status": "客户端创建失败"}
        return {
            "enabled": True,
            "provider": f"ModelScope ({self.model})",
            "status": "就绪"
        }

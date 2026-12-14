"""
配置管理模块 - 精简版
"""
import json
import os
import logging

_APP_DIR = os.path.dirname(os.path.abspath(__file__))

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(name)s: %(message)s',
    handlers=[
        logging.FileHandler(os.path.join(_APP_DIR, 'ai_assistant.log'), encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

class Config:
    """全局配置管理"""

    def __init__(self, config_file=None):
        if config_file is None:
            self.config_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")
        else:
            self.config_file = config_file
        self.config = self.load_default_config()
        self._ensure_config_file()
        self.load()

    def _ensure_config_file(self):
        """首次运行：从 config.example.json 生成 config.json，避免用户手动复制。"""
        if os.path.exists(self.config_file):
            return
        example = os.path.join(_APP_DIR, "config.example.json")
        try:
            if os.path.exists(example):
                with open(example, "r", encoding="utf-8") as f:
                    content = f.read()
            else:
                content = json.dumps(self.config, indent=4, ensure_ascii=False)
            with open(self.config_file, "w", encoding="utf-8") as f:
                f.write(content)
            logger.info("首次运行：已从示例生成配置文件 %s", self.config_file)
        except OSError as e:
            # 只读目录等场景：继续用内存默认配置，不阻断启动
            logger.warning("无法生成配置文件，将使用内存默认配置: %s", e)

    def load_default_config(self):
        """加载默认配置"""
        return {
            "active_provider": "ollama",
            "ollama": {
                "enabled": False,
                "host": "127.0.0.1",
                "port": 11434,
                "timeout": 60,
                "model_directory": "",
                "active_model": "",
                "default_model": "qwen3.5:4b"
            },
            "ai": {
                "enabled": False,
                "api_key": "",
                "model": "Qwen/Qwen3.5-35B-A3B"
            },
            "input": {
                "hotkey": "f8"
            },
            "knowledge_base": {
                "fallback_to_ai": True
            },
            "typing": {                      # 新增打字设置
                "speed": 0.6,                # 基础延迟（秒/字）
                "random_pause": False        # 是否启用随机卡顿
            },
            "retrieval": {                   # 语义召回（第一步）
                "mode": "semantic",          # semantic | fuzzy（fuzzy 为升级前行为）
                "model_dir": "models/bge-small-zh-v1.5",
                "max_len": 128,
                "top_k": 5,
                "t_high": 0.74,              # 自动作答阈值（已按 50 条用例校准）
                "t_low": 0.60,               # 低于此值判未命中
                "margin": 0.13,              # top1 与 top2 的最小分差
                "hybrid": False,             # 是否启用 BM25 混合（本题库实测负收益，默认关）
                "alpha": 0.65,               # 混合时向量分的权重
                "cache_dir": ".cache/semantic"
            }
        }

    def load(self):
        """从文件加载配置"""
        if os.path.exists(self.config_file):
            try:
                with open(self.config_file, 'r', encoding='utf-8') as f:
                    loaded = json.load(f)
                    self._merge_config(loaded)
            except Exception as e:
                logger.error(f"加载配置失败: {e}")

    def _merge_config(self, loaded):
        """合并配置"""
        for key in self.config:
            if key in loaded:
                if isinstance(self.config[key], dict):
                    self.config[key].update(loaded[key])
                else:
                    self.config[key] = loaded[key]

    def save(self):
        """保存配置到文件"""
        try:
            with open(self.config_file, 'w', encoding='utf-8') as f:
                json.dump(self.config, f, indent=4, ensure_ascii=False)
            return True
        except Exception as e:
            logger.error(f"保存配置失败: {e}")
            return False

    def get(self, key, default=None):
        """获取配置值"""
        keys = key.split('.')
        value = self.config
        for k in keys:
            if isinstance(value, dict) and k in value:
                value = value[k]
            else:
                return default
        return value

    def set(self, key, value):
        """设置配置值"""
        keys = key.split('.')
        target = self.config
        for k in keys[:-1]:
            if k not in target:
                target[k] = {}
            target = target[k]
        target[keys[-1]] = value


# 全局配置实例
config = Config()
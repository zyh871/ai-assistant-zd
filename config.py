"""
配置管理模块
"""
import json
import os

class Config:
    """全局配置管理"""

    def __init__(self, config_file="config.json"):
        self.config_file = config_file
        self.config = self.load_default_config()
        self.load()

    def load_default_config(self):
        """加载默认配置"""
        return {
            "ai": {
                "provider": "ollama",
                "ollama": {
                    "base_url": "http://localhost:11434",
                    "model": "llama2",
                    "temperature": 0.1
                },
                "openai": {
                    "api_key": "",
                    "model": "gpt-3.5-turbo"
                }
            },
            "input": {
                "mode": "hotkey",
                "mouse_button": "left",
                "hotkey": "f9",          # 为避免与独立F8冲突，默认改为f9
                "enable_area_filter": False,
                "trigger_area": {
                    "x1": 0, "y1": 0,
                    "x2": 1920, "y2": 1080
                }
            },
            "typing": {
                "min_delay": 0.05,
                "max_delay": 0.2,
                "punctuation_delay": 0.2,
                "use_clipboard": False
            },
            "slow_typing": {
                "enabled": True,
                "chars_per_minute": 3,
                "hotkey_to_current_window": "f9",
                "hotkey_to_word": "f10",
                "hotkey_stop": "esc"
            },
            "clipboard": {
                "monitoring_enabled": False,
                "auto_detect": True
            },
            "knowledge_base": {
                "formats": ["docx", "pdf", "txt", "md"],
                "enable_fuzzy_match": True,
                "match_threshold": 0.6,
                "fallback_to_ai": True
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
                print(f"加载配置失败: {e}")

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
            print(f"保存配置失败: {e}")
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
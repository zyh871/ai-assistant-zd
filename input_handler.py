"""
输入处理器 - 精简版，仅保留全局热键功能
"""
import threading
import time
import logging
from abc import ABC, abstractmethod
from typing import Callable, Optional

logger = logging.getLogger(__name__)

try:
    import keyboard
    HAS_KEYBOARD = True
except ImportError:
    HAS_KEYBOARD = False


class GlobalHotkeyManager:
    """全局快捷键管理器 - 支持多回调"""

    def __init__(self):
        self.hotkeys = {}  # hotkey_string -> list of callbacks
        self.running = False

    def register(self, hotkey_str, callback):
        """注册一个全局热键，支持多个回调"""
        if not HAS_KEYBOARD:
            logger.error("keyboard库未安装，无法使用热键功能")
            return False

        try:
            if hotkey_str not in self.hotkeys:
                # 首次注册，添加热键
                keyboard.add_hotkey(hotkey_str, lambda: self._trigger(hotkey_str))
                self.hotkeys[hotkey_str] = []
            self.hotkeys[hotkey_str].append(callback)
            logger.info(f"热键已注册: {hotkey_str}")
            return True
        except Exception as e:
            logger.error(f"注册热键失败 {hotkey_str}: {e}")
            return False

    def _trigger(self, hotkey_str):
        """触发指定热键的所有回调"""
        for cb in self.hotkeys.get(hotkey_str, []):
            try:
                cb()
            except Exception as e:
                logger.error(f"热键回调执行错误: {e}")

    def unregister(self, hotkey_str, callback=None):
        """移除热键，可指定回调；若不指定则移除所有"""
        if hotkey_str not in self.hotkeys:
            return False
        if callback is None:
            # 移除整个热键
            try:
                keyboard.remove_hotkey(hotkey_str)
                del self.hotkeys[hotkey_str]
                return True
            except:
                return False
        else:
            # 移除特定回调
            if callback in self.hotkeys[hotkey_str]:
                self.hotkeys[hotkey_str].remove(callback)
                if not self.hotkeys[hotkey_str]:
                    # 无回调时移除热键
                    try:
                        keyboard.remove_hotkey(hotkey_str)
                        del self.hotkeys[hotkey_str]
                    except:
                        pass
                return True
        return False

    def unregister_all(self):
        """移除所有热键"""
        for hotkey_str in list(self.hotkeys.keys()):
            self.unregister(hotkey_str)


class InputHandlerManager:
    """输入处理器管理器 - 简化版，仅提供热键注册"""

    def __init__(self):
        self.global_hotkey_manager = GlobalHotkeyManager()

    def register_global_hotkey(self, hotkey_str, callback):
        """注册全局热键"""
        return self.global_hotkey_manager.register(hotkey_str, callback)

    def unregister_global_hotkey(self, hotkey_str, callback=None):
        """注销全局热键"""
        return self.global_hotkey_manager.unregister(hotkey_str, callback)

    def unregister_all_global_hotkeys(self):
        """注销所有热键"""
        self.global_hotkey_manager.unregister_all()
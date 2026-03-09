"""
优化后的输入处理器 - 解决鼠标监听冲突问题
"""
import threading
import time
import platform
from abc import ABC, abstractmethod
from typing import Callable, Optional, List

IS_WINDOWS = platform.system() == "Windows"

if IS_WINDOWS:
    try:
        import win32api
        import win32con
        HAS_WIN32 = True
    except ImportError:
        HAS_WIN32 = False
else:
    HAS_WIN32 = False

try:
    import keyboard
    HAS_KEYBOARD = True
except ImportError:
    HAS_KEYBOARD = False

try:
    from pynput import mouse
    HAS_PYNPUT = True
except ImportError:
    HAS_PYNPUT = False


class GlobalHotkeyManager:
    """全局快捷键管理器 - 支持多回调"""

    def __init__(self):
        self.hotkeys = {}  # hotkey_string -> list of callbacks
        self.running = False

    def register(self, hotkey_str, callback):
        """注册一个全局热键，支持多个回调"""
        if not HAS_KEYBOARD:
            print("keyboard库未安装，无法使用热键功能")
            return False

        try:
            if hotkey_str not in self.hotkeys:
                # 首次注册，添加热键
                keyboard.add_hotkey(hotkey_str, lambda: self._trigger(hotkey_str))
                self.hotkeys[hotkey_str] = []
            self.hotkeys[hotkey_str].append(callback)
            print(f"热键已注册: {hotkey_str}")
            return True
        except Exception as e:
            print(f"注册热键失败 {hotkey_str}: {e}")
            return False

    def _trigger(self, hotkey_str):
        """触发指定热键的所有回调"""
        for cb in self.hotkeys.get(hotkey_str, []):
            try:
                cb()
            except Exception as e:
                print(f"热键回调执行错误: {e}")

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


class InputHandler(ABC):
    """输入处理器抽象基类"""

    def __init__(self):
        self.callback: Optional[Callable] = None
        self.enabled = False

    @abstractmethod
    def start(self):
        """启动监听"""
        pass

    @abstractmethod
    def stop(self):
        """停止监听"""
        pass

    def set_callback(self, callback: Callable):
        self.callback = callback

    def _trigger(self, *args, **kwargs):
        if self.callback and self.enabled:
            self.callback(*args, **kwargs)


class HotkeyHandler(InputHandler):
    """热键处理器 - 使用keyboard库，通过GlobalHotkeyManager实现"""

    def __init__(self, hotkey="f9", global_manager=None):
        super().__init__()
        self.hotkey = hotkey
        self.manager = global_manager or GlobalHotkeyManager()

    def start(self):
        if not HAS_KEYBOARD:
            print("keyboard库未安装，无法使用热键功能")
            return
        self.enabled = True
        self.manager.register(self.hotkey, self._trigger)

    def stop(self):
        self.enabled = False
        self.manager.unregister(self.hotkey, self._trigger)

    def update_hotkey(self, new_hotkey: str):
        self.stop()
        self.hotkey = new_hotkey
        self.start()


class WindowsMousePollingHandler(InputHandler):
    """Windows鼠标状态轮询处理器 - 避免全局钩子冲突"""

    def __init__(self, button="left", area_filter=None):
        super().__init__()
        self.button = button
        self.area_filter = area_filter
        self.running = False
        self.thread = None
        self.last_state = False
        self.button_map = {
            "left": win32con.VK_LBUTTON,
            "right": win32con.VK_RBUTTON,
            "middle": win32con.VK_MBUTTON
        }

    def start(self):
        if not HAS_WIN32:
            print("win32api未安装，无法使用鼠标轮询功能")
            return
        self.running = True
        self.enabled = True
        self.thread = threading.Thread(target=self._poll_loop, daemon=True)
        self.thread.start()
        print("鼠标轮询监听已启动")

    def stop(self):
        self.running = False
        self.enabled = False
        if self.thread:
            self.thread.join(timeout=1)
        print("鼠标轮询监听已停止")

    def _poll_loop(self):
        vk = self.button_map.get(self.button, win32con.VK_LBUTTON)
        while self.running:
            try:
                state = win32api.GetAsyncKeyState(vk) < 0
                if state and not self.last_state:
                    if self._check_area():
                        self._trigger()
                self.last_state = state
            except Exception as e:
                print(f"鼠标轮询错误: {e}")
            time.sleep(0.01)

    def _check_area(self) -> bool:
        if not self.area_filter:
            return True
        try:
            x, y = win32api.GetCursorPos()
            x1, y1, x2, y2 = self.area_filter
            if x1 > x2:
                x1, x2 = x2, x1
            if y1 > y2:
                y1, y2 = y2, y1
            return x1 <= x <= x2 and y1 <= y <= y2
        except:
            return True


class InputHandlerManager:
    """输入处理器管理器 - 统一接口"""

    def __init__(self):
        self.handlers = {}
        self.current_handler = None
        self._callback = None
        self.global_hotkey_manager = GlobalHotkeyManager()
        self._init_handlers()

    def _init_handlers(self):
        if HAS_KEYBOARD:
            self.handlers['hotkey'] = HotkeyHandler("f9", self.global_hotkey_manager)
        if HAS_WIN32:
            self.handlers['mouse_polling'] = WindowsMousePollingHandler("left")

    def set_callback(self, callback: Callable):
        self._callback = callback
        for handler in self.handlers.values():
            handler.set_callback(callback)

    def start(self, mode: str = "hotkey", **kwargs):
        if mode not in self.handlers:
            print(f"不支持的监听模式: {mode}")
            return False

        self.stop()
        handler = self.handlers[mode]

        if mode == 'hotkey' and 'hotkey' in kwargs:
            handler.update_hotkey(kwargs['hotkey'])
        elif 'mouse' in mode and 'button' in kwargs:
            handler.button = kwargs['button']
        if 'area_filter' in kwargs:
            handler.area_filter = kwargs['area_filter']

        handler.set_callback(self._callback)
        handler.start()
        self.current_handler = handler
        return True

    def stop(self):
        if self.current_handler:
            self.current_handler.stop()
            self.current_handler = None

    def get_available_modes(self) -> list:
        return list(self.handlers.keys())

    def is_running(self) -> bool:
        return self.current_handler is not None and self.current_handler.enabled

    def register_global_hotkey(self, hotkey_str, callback):
        return self.global_hotkey_manager.register(hotkey_str, callback)

    def unregister_global_hotkey(self, hotkey_str, callback=None):
        return self.global_hotkey_manager.unregister(hotkey_str, callback)

    def unregister_all_global_hotkeys(self):
        self.global_hotkey_manager.unregister_all()
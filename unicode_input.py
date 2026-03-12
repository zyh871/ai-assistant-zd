import ctypes
import ctypes.wintypes
import time

# 常量定义
INPUT_KEYBOARD = 1
KEYEVENTF_UNICODE = 0x0004
KEYEVENTF_KEYUP = 0x0002

# 定义结构体
class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ('wVk', ctypes.wintypes.WORD),
        ('wScan', ctypes.wintypes.WORD),
        ('dwFlags', ctypes.wintypes.DWORD),
        ('time', ctypes.wintypes.DWORD),
        ('dwExtraInfo', ctypes.POINTER(ctypes.c_ulong))
    ]

class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ('dx', ctypes.wintypes.LONG),
        ('dy', ctypes.wintypes.LONG),
        ('mouseData', ctypes.wintypes.DWORD),
        ('dwFlags', ctypes.wintypes.DWORD),
        ('time', ctypes.wintypes.DWORD),
        ('dwExtraInfo', ctypes.POINTER(ctypes.c_ulong))
    ]

class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ('uMsg', ctypes.wintypes.DWORD),
        ('wParamL', ctypes.wintypes.WORD),
        ('wParamH', ctypes.wintypes.WORD)
    ]

class _INPUTunion(ctypes.Union):
    _fields_ = [
        ('ki', KEYBDINPUT),
        ('mi', MOUSEINPUT),
        ('hi', HARDWAREINPUT)
    ]

class INPUT(ctypes.Structure):
    _fields_ = [
        ('type', ctypes.wintypes.DWORD),
        ('union', _INPUTunion)
    ]

def send_unicode_char(char):
    """发送单个 Unicode 字符"""
    # 按下事件
    ki_down = KEYBDINPUT(0, ord(char), KEYEVENTF_UNICODE, 0, None)
    union_down = _INPUTunion()
    union_down.ki = ki_down
    input_down = INPUT(INPUT_KEYBOARD, union_down)

    # 弹起事件
    ki_up = KEYBDINPUT(0, ord(char), KEYEVENTF_UNICODE | KEYEVENTF_KEYUP, 0, None)
    union_up = _INPUTunion()
    union_up.ki = ki_up
    input_up = INPUT(INPUT_KEYBOARD, union_up)

    # 发送事件
    ctypes.windll.user32.SendInput(1, ctypes.byref(input_down), ctypes.sizeof(INPUT))
    ctypes.windll.user32.SendInput(1, ctypes.byref(input_up), ctypes.sizeof(INPUT))

def type_unicode_string(text, interval=500.0):
    """模拟逐字输入 Unicode 字符串"""
    for ch in text:
        send_unicode_char(ch)
        time.sleep(interval)
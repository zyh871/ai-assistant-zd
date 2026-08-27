import ctypes
import ctypes.wintypes
import time

INPUT_KEYBOARD = 1
KEYEVENTF_UNICODE = 0x0004
KEYEVENTF_KEYUP = 0x0002
VK_RETURN = 0x0D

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

def _send_unicode_scan(scan_code, down=True):
    """发送单个 UTF-16 码元（按下或抬起）"""
    flags = KEYEVENTF_UNICODE if down else (KEYEVENTF_UNICODE | KEYEVENTF_KEYUP)
    ki = KEYBDINPUT(0, scan_code, flags, 0, None)
    union = _INPUTunion()
    union.ki = ki
    inp = INPUT(INPUT_KEYBOARD, union)
    ctypes.windll.user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))

def _send_key_event_unicode(char):
    """发送 Unicode 字符，自动处理 BMP 之外的代理对"""
    code = ord(char)
    if code > 0xFFFF:
        # 非 BMP 字符（如 emoji）需用 UTF-16 代理对，Windows 自动组合
        hi = 0xD800 | ((code - 0x10000) >> 10)
        lo = 0xDC00 | ((code - 0x10000) & 0x3FF)
        for scan in (hi, lo):
            _send_unicode_scan(scan, down=True)
            _send_unicode_scan(scan, down=False)
    else:
        _send_unicode_scan(code, down=True)
        _send_unicode_scan(code, down=False)

def _send_enter_key():
    """使用虚拟键码发送 Enter 键，更可靠"""
    ki_down = KEYBDINPUT(VK_RETURN, 0, 0, 0, None)
    union_down = _INPUTunion()
    union_down.ki = ki_down
    input_down = INPUT(INPUT_KEYBOARD, union_down)

    ki_up = KEYBDINPUT(VK_RETURN, 0, KEYEVENTF_KEYUP, 0, None)
    union_up = _INPUTunion()
    union_up.ki = ki_up
    input_up = INPUT(INPUT_KEYBOARD, union_up)

    ctypes.windll.user32.SendInput(1, ctypes.byref(input_down), ctypes.sizeof(INPUT))
    ctypes.windll.user32.SendInput(1, ctypes.byref(input_up), ctypes.sizeof(INPUT))

def send_unicode_char(char, auto_enter=False):
    """发送单个 Unicode 字符，支持自动触发 Enter"""
    if char == '\n':
        _send_enter_key()
    else:
        _send_key_event_unicode(char)

        if auto_enter and char in (':', ';'):
            _send_enter_key()

def type_unicode_string(text, interval=5.0, auto_enter=False):
    """模拟逐字输入 Unicode 字符串"""
    for ch in text:
        send_unicode_char(ch, auto_enter)
        time.sleep(interval)

import difflib
import pyperclip

def get_clipboard_text():
    """读取剪贴板文本"""
    try:
        return pyperclip.paste()
    except:
        return ""

def match_question(text, question_list, cutoff=0.6):
    """
    模糊匹配题目，返回 (最佳匹配, 相似度)
    """
    if not text or not question_list:
        return None, 0.0
    # 使用 difflib 获取最佳匹配
    matches = difflib.get_close_matches(text, question_list, n=1, cutoff=cutoff)
    if matches:
        best = matches[0]
        ratio = difflib.SequenceMatcher(None, text, best).ratio()
        return best, ratio
    return None, 0.0
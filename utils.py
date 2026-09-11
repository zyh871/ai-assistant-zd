"""
文本匹配工具 - 题目归一化与模糊匹配
"""
import difflib
import logging
import re
import unicodedata

logger = logging.getLogger(__name__)

try:
    from opencc import OpenCC
    _OPENCC = OpenCC('t2s')
except Exception:
    _OPENCC = None

# 题号前缀：第3题 / （1） / 【1】 / (1) / 12. / 3、 / 一、 / 三：
_NUMBER_PREFIX_RE = re.compile(
    r'^\s*(?:'
    r'第\s*[0-9]+\s*[题問问]'
    r'|[\(\（\[\【]\s*(?:[0-9]+|[一二三四五六七八九十]+)\s*[\)\）\]\】]'
    r'|[0-9]+\s*[\.、,，:：\)\）]'
    r'|[一二三四五六七八九十]{1,3}\s*[\.、,，:：\)\）]'
    r')\s*(?=[^\d])'
)

_PUNCT_CHARS = (
    "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~"
    "！＂＃＄％＆＇（）＊＋，－．／：；＜＝＞？＠［＼］＾＿｀｛｜｝～"
    "、。〈〉《》「」『』【】〔〕·…—–‥〜"
)
_PUNCT_RE = re.compile('[' + re.escape(_PUNCT_CHARS) + r'\s]+')

MIN_STEM_CHARS = 4


def strip_question_number(text):
    """剥离题号前缀：'1. 什么是BFC？' -> '什么是BFC？'。

    末尾的负向前瞻用于避免误伤小数（'3.14 是什么' 不会被当成题号剥掉）。
    """
    if not isinstance(text, str):
        return ''
    stripped = _NUMBER_PREFIX_RE.sub('', text, count=1).strip()
    return stripped if len(stripped) >= MIN_STEM_CHARS else text.strip()


def normalize_text(text):
    """归一化：剥题号 -> 繁转简 -> 全角转半角 -> 转小写 -> 去标点与空白。

    opencc 为可选依赖，未安装时自动跳过繁简转换，其余步骤不受影响。
    """
    if not isinstance(text, str):
        return ''
    result = strip_question_number(text)
    if _OPENCC is not None:
        try:
            result = _OPENCC.convert(result)
        except Exception:
            logger.debug("繁简转换失败，跳过", exc_info=True)
    result = unicodedata.normalize('NFKC', result)
    result = result.lower()
    return _PUNCT_RE.sub('', result)


class QuestionMatcher:
    """题库匹配器。

    题库在装载时一次性归一化并缓存，匹配时只需归一化待查文本，
    避免每次匹配都重复处理整份题库。
    """

    def __init__(self, questions=None, cutoff=0.6):
        self.cutoff = cutoff
        self._entries = []
        self._by_norm = {}
        self.build(questions)

    def __len__(self):
        return len(self._entries)

    def build(self, questions):
        """重建索引，questions 为原始题目字符串列表"""
        self._entries = []
        self._by_norm = {}
        total = 0
        for item in questions or []:
            total += 1
            if not isinstance(item, str):
                logger.warning(f"跳过非字符串题目: {item!r}")
                continue
            norm = normalize_text(item)
            if not norm:
                logger.warning(f"题目归一化后为空，已跳过: {item!r}")
                continue
            self._entries.append((norm, item))
            self._by_norm.setdefault(norm, item)
        if total:
            logger.info(f"题库索引构建完成: {len(self._entries)}/{total} 条可用")

    def _best_fuzzy(self, query, cutoff):
        """遍历候选计算最佳相似度。禁用 autojunk，避免长文本中高频字符被误当垃圾元素忽略"""
        best_score = 0.0
        best_norm = None
        matcher = difflib.SequenceMatcher(autojunk=False)
        matcher.set_seq2(query)
        for norm, _original in self._entries:
            matcher.set_seq1(norm)
            if matcher.real_quick_ratio() < cutoff or matcher.quick_ratio() < cutoff:
                continue
            score = matcher.ratio()
            if score > best_score:
                best_score = score
                best_norm = norm
        return best_norm, best_score

    def match(self, text, cutoff=None):
        """匹配题目，返回 (题库中的原始题目, 相似度)。

        未命中返回 (None, 0.0)。匹配过程异常一律按未命中处理，不向上抛出。
        """
        threshold = self.cutoff if cutoff is None else cutoff
        try:
            if not isinstance(text, str) or not text.strip():
                return None, 0.0
            if not self._entries:
                return None, 0.0

            query = normalize_text(text)
            if not query:
                return None, 0.0

            exact = self._by_norm.get(query)
            if exact is not None:
                return exact, 1.0

            best_norm, score = self._best_fuzzy(query, threshold)
            if best_norm is None:
                return None, 0.0
            return self._by_norm.get(best_norm), score
        except Exception:
            logger.exception("题目匹配过程异常，按未命中处理")
            return None, 0.0


def match_question(text, question_list, cutoff=0.6):
    """兼容旧接口。批量场景请复用 QuestionMatcher 实例以利用索引缓存。"""
    return QuestionMatcher(question_list, cutoff=cutoff).match(text)

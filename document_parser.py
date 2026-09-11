"""
增强的文档解析模块 - 支持多种格式
"""
import os
import re
import json
import logging
from abc import ABC, abstractmethod
from typing import List, Tuple, Dict, Optional
from docx import Document

logger = logging.getLogger(__name__)

class DocumentParser(ABC):
    """文档解析器抽象基类"""

    @abstractmethod
    def parse(self, file_path: str) -> Tuple[List[str], Dict[str, str]]:
        """解析文档，返回 (题目列表, 题目到答案的映射)"""
        pass

    @abstractmethod
    def is_supported(self, file_path: str) -> bool:
        """检查是否支持该文件类型"""
        pass


class DocxParser(DocumentParser):
    """Word文档解析器 - 增强版"""

    def __init__(self):
        self.supported_extensions = ['.docx']

    def is_supported(self, file_path: str) -> bool:
        ext = os.path.splitext(file_path)[1].lower()
        return ext in self.supported_extensions

    def parse(self, file_path: str) -> Tuple[List[str], Dict[str, str]]:
        """解析Word文档，合并多种识别方式，去重"""
        doc = Document(file_path)
        questions_answers = {}  # 临时字典，避免重复

        # 方法1: 按样式识别
        qa1 = self._parse_by_style(doc)
        questions_answers.update(qa1)

        # 方法2: 按字体加粗识别
        qa2 = self._parse_by_bold(doc)
        for q, a in qa2.items():
            if q not in questions_answers:
                questions_answers[q] = a

        # 方法3: 按编号识别
        qa3 = self._parse_by_numbering(doc)
        for q, a in qa3.items():
            if q not in questions_answers:
                questions_answers[q] = a

        questions = [q for q in questions_answers.keys() if q.strip()]
        return questions, questions_answers

    def _parse_by_style(self, doc) -> Dict[str, str]:
        """按样式识别标题"""
        result = {}
        i = 0
        while i < len(doc.paragraphs):
            para = doc.paragraphs[i]
            if para.style.name.startswith('Heading'):
                question = para.text.strip()
                if question:
                    answer_lines = []
                    i += 1
                    while i < len(doc.paragraphs) and not doc.paragraphs[i].style.name.startswith('Heading'):
                        text = doc.paragraphs[i].text.strip()
                        if text:
                            answer_lines.append(text)
                        i += 1
                    result[question] = '\n'.join(answer_lines)
                else:
                    i += 1
            else:
                i += 1
        return result

    def _parse_by_bold(self, doc) -> Dict[str, str]:
        """按字体加粗识别题目"""
        result = {}
        current_question = None
        answer_lines = []

        for para in doc.paragraphs:
            text = para.text.strip()
            if not text:
                continue

            is_bold = False
            if para.runs:
                for run in para.runs:
                    if run.bold:
                        is_bold = True
                        break

            if is_bold:
                if current_question and answer_lines:
                    result[current_question] = '\n'.join(answer_lines)
                current_question = text
                answer_lines = []
            elif current_question:
                answer_lines.append(text)

        if current_question and answer_lines:
            result[current_question] = '\n'.join(answer_lines)

        return result

    def _parse_by_numbering(self, doc) -> Dict[str, str]:
        """按编号识别题目"""
        result = {}
        patterns = [
            r'^(\d+)[\.、]\s*',
            r'^（(\d+)）\s*',
            r'^【(\d+)】\s*',
            r'^第(\d+)题\s*',
            r'^[\(（](\d+)[\)）]\s*',
        ]

        current_question = None
        answer_lines = []

        for para in doc.paragraphs:
            text = para.text.strip()
            if not text:
                continue

            is_numbered = False
            for pattern in patterns:
                if re.match(pattern, text):
                    is_numbered = True
                    if current_question and answer_lines:
                        result[current_question] = '\n'.join(answer_lines)
                    current_question = text
                    answer_lines = []
                    break

            if not is_numbered and current_question:
                answer_lines.append(text)

        if current_question and answer_lines:
            result[current_question] = '\n'.join(answer_lines)

        return result


class TextParser(DocumentParser):
    """纯文本解析器"""

    def __init__(self):
        self.supported_extensions = ['.txt', '.md', '.text']

    def is_supported(self, file_path: str) -> bool:
        ext = os.path.splitext(file_path)[1].lower()
        return ext in self.supported_extensions

    def parse(self, file_path: str) -> Tuple[List[str], Dict[str, str]]:
        """解析文本文件"""
        questions = []
        answers = {}

        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                lines = f.readlines()
        except UnicodeDecodeError:
            try:
                with open(file_path, 'r', encoding='gbk') as f:
                    lines = f.readlines()
            except:
                return [], {}

        question_patterns = [
            r'^(\d+)[\.、]\s*',
            r'^（(\d+)）\s*',
            r'^【(\d+)】\s*',
            r'^第(\d+)题\s*',
            r'^#{1,6}\s+',
        ]

        current_question = None
        answer_lines = []

        for line in lines:
            line = line.rstrip('\n\r')
            if not line.strip():
                continue

            is_question = any(re.match(pattern, line) for pattern in question_patterns)

            if is_question:
                if current_question is not None:
                    answers[current_question] = '\n'.join(answer_lines)
                current_question = line.strip()
                if current_question not in answers:
                    # 先登记空答案占位，保证 questions 的每一项都能在 answers 中查到。
                    # 否则「无答案的题目」会进入 questions 却不在 answers 里，
                    # 命中后取不到答案会退回上一题的内容。
                    questions.append(current_question)
                    answers[current_question] = ''
                answer_lines = []
            elif current_question is not None:
                answer_lines.append(line.strip())

        if current_question is not None:
            answers[current_question] = '\n'.join(answer_lines)

        return questions, answers


class JsonParser(DocumentParser):
    """JSON格式解析器"""

    def __init__(self):
        self.supported_extensions = ['.json']

    def is_supported(self, file_path: str) -> bool:
        ext = os.path.splitext(file_path)[1].lower()
        return ext in self.supported_extensions

    @staticmethod
    def _add_entry(questions, answers, question, answer):
        """登记一条题库记录，保证 questions 与 answers 键集一致、且值均为字符串"""
        if not isinstance(question, str):
            logger.warning(f"跳过非字符串题目: {question!r}")
            return
        q_clean = question.strip()
        if not q_clean:
            logger.warning("跳过空题目")
            return
        if isinstance(answer, (dict, list)):
            logger.warning(f"题目「{q_clean}」的答案不是文本，已转为字符串保存")
        if q_clean not in answers:
            questions.append(q_clean)
        answers[q_clean] = '' if answer is None else str(answer)

    def parse(self, file_path: str) -> Tuple[List[str], Dict[str, str]]:
        """解析JSON文件。格式或编码异常会抛出 ValueError，便于界面提示具体位置。"""
        questions = []
        answers = {}

        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except json.JSONDecodeError as e:
            message = f"题库 JSON 格式错误：第 {e.lineno} 行第 {e.colno} 列 — {e.msg}"
            logger.error(message)
            raise ValueError(message) from e
        except UnicodeDecodeError:
            try:
                with open(file_path, 'r', encoding='gbk') as f:
                    data = json.load(f)
            except Exception as e:
                message = f"题库 JSON 编码识别失败，请将文件另存为 UTF-8 编码：{e}"
                logger.error(message)
                raise ValueError(message) from e

        if isinstance(data, list):
            for index, item in enumerate(data):
                if not isinstance(item, dict):
                    logger.warning(f"跳过第 {index + 1} 条非法记录（不是对象）: {item!r}")
                    continue
                question = item.get('question', item.get('问题', ''))
                answer = item.get('answer', item.get('答案', ''))
                self._add_entry(questions, answers, question, answer)
        elif isinstance(data, dict):
            for question, answer in data.items():
                self._add_entry(questions, answers, question, answer)
        else:
            message = f"题库 JSON 顶层结构必须是数组或对象，当前为 {type(data).__name__}"
            logger.error(message)
            raise ValueError(message)

        if not questions:
            logger.warning(f"题库中没有解析出任何有效题目: {file_path}")

        return questions, answers


class DocumentParserManager:
    """文档解析器管理器"""

    def __init__(self):
        self.parsers = [
            DocxParser(),
            TextParser(),
            JsonParser()
        ]

    def get_parser(self, file_path: str) -> Optional[DocumentParser]:
        for parser in self.parsers:
            if parser.is_supported(file_path):
                return parser
        return None

    def parse(self, file_path: str) -> Tuple[List[str], Dict[str, str]]:
        parser = self.get_parser(file_path)
        if parser:
            return parser.parse(file_path)
        message = f"不支持的题库文件格式：{os.path.basename(file_path)}（支持 {self.get_supported_formats()}）"
        logger.error(message)
        raise ValueError(message)

    def get_supported_formats(self) -> str:
        formats = []
        for parser in self.parsers:
            formats.extend(parser.supported_extensions)
        return ", ".join(set(formats))
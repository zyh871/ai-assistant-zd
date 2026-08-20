"""
增强的文档解析模块 - 支持多种格式
"""
import os
import re
import json
import tempfile
from abc import ABC, abstractmethod
from typing import List, Tuple, Dict, Optional
from docx import Document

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

            is_question = False
            for pattern in question_patterns:
                if re.match(pattern, line):
                    is_question = True
                    break

            if is_question:
                if current_question and answer_lines:
                    answers[current_question] = '\n'.join(answer_lines)
                    answer_lines = []
                current_question = line.strip()
                questions.append(current_question)
            elif current_question:
                answer_lines.append(line.strip())

        if current_question and answer_lines:
            answers[current_question] = '\n'.join(answer_lines)

        return questions, answers


class PdfParser(DocumentParser):
    """PDF文档解析器"""

    def __init__(self):
        self.supported_extensions = ['.pdf']

    def is_supported(self, file_path: str) -> bool:
        ext = os.path.splitext(file_path)[1].lower()
        return ext in self.supported_extensions

    def parse(self, file_path: str) -> Tuple[List[str], Dict[str, str]]:
        """解析PDF文件"""
        try:
            import pypdf
        except ImportError:
            return self._parse_with_fallback(file_path)

        try:
            reader = pypdf.PdfReader(file_path)
            text = ""
            for page in reader.pages:
                text += page.extract_text() + "\n"

            fd, tmp_path = tempfile.mkstemp(suffix='.txt', encoding='utf-8')
            try:
                with os.fdopen(fd, 'w', encoding='utf-8') as tmp:
                    tmp.write(text)
                parser = TextParser()
                questions, answers = parser.parse(tmp_path)
                return questions, answers
            finally:
                if os.path.exists(tmp_path):
                    os.unlink(tmp_path)

        except Exception as e:
            print(f"PDF解析错误: {e}")
            return self._parse_with_fallback(file_path)

    def _parse_with_fallback(self, file_path: str) -> Tuple[List[str], Dict[str, str]]:
        """使用备用方法解析PDF"""
        try:
            import fitz  # PyMuPDF
        except ImportError:
            return [], {}

        try:
            doc = fitz.open(file_path)
            text = ""
            for page in doc:
                text += page.get_text() + "\n"
            doc.close()

            fd, tmp_path = tempfile.mkstemp(suffix='.txt', encoding='utf-8')
            try:
                with os.fdopen(fd, 'w', encoding='utf-8') as tmp:
                    tmp.write(text)
                parser = TextParser()
                questions, answers = parser.parse(tmp_path)
                return questions, answers
            finally:
                if os.path.exists(tmp_path):
                    os.unlink(tmp_path)

        except Exception as e:
            print(f"PyMuPDF解析错误: {e}")
            return [], {}


class JsonParser(DocumentParser):
    """JSON格式解析器"""

    def __init__(self):
        self.supported_extensions = ['.json']

    def is_supported(self, file_path: str) -> bool:
        ext = os.path.splitext(file_path)[1].lower()
        return ext in self.supported_extensions

    def parse(self, file_path: str) -> Tuple[List[str], Dict[str, str]]:
        """解析JSON文件"""
        questions = []
        answers = {}

        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)

            if isinstance(data, list):
                for item in data:
                    if isinstance(item, dict):
                        q = item.get('question', item.get('问题', ''))
                        a = item.get('answer', item.get('答案', ''))
                        if q:
                            questions.append(q)
                            answers[q] = a
            elif isinstance(data, dict):
                for q, a in data.items():
                    if isinstance(q, str) and q.strip():
                        q_clean = q.strip()
                        questions.append(q_clean)
                        answers[q_clean] = str(a)
        except Exception as e:
            print(f"JSON解析错误: {e}")

        return questions, answers


class DocumentParserManager:
    """文档解析器管理器"""

    def __init__(self):
        self.parsers = [
            DocxParser(),
            PdfParser(),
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
        return [], {}

    def get_supported_formats(self) -> str:
        formats = []
        for parser in self.parsers:
            formats.extend(parser.supported_extensions)
        return ", ".join(set(formats))
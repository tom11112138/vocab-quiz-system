"""
文档解析服务
- 解析 .doc 和 .docx 文件，提取纯文本
- 智能识别词汇列表（每行一个词）
- 调用 LLM 服务为每个词生成释义
"""
import re
import os
import subprocess
import logging
import tempfile
from typing import List, Dict

from backend.services.llm_service import parse_words_with_llm
from backend.database import get_db
from backend.config import settings

logger = logging.getLogger(__name__)


# ============================================================
# .docx 解析
# ============================================================

def extract_text_from_docx(file_path: str) -> str:
    """从 .docx 文件提取纯文本内容"""
    from docx import Document
    doc = Document(file_path)
    paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
    return "\n".join(paragraphs)


# ============================================================
# .doc 解析（多策略）
# ============================================================

def extract_text_from_doc(file_path: str) -> str:
    """
    从老版 .doc 文件提取纯文本内容
    使用多策略降级：
      1. LibreOffice 转换（Linux/macOS/Windows 最推荐）
      2. Windows Word COM 自动化
      3. antiword 命令行工具
      4. catdoc 命令行工具
      5. olefile 二进制文本提取（最基础）
    """
    text = ""

    # ---- 策略 1: LibreOffice 转换 ----
    text = _convert_via_libreoffice(file_path)
    if text:
        logger.info("Extracted text via LibreOffice conversion")
        return text

    # ---- 策略 2: Windows Word COM ----
    text = _convert_via_win32com(file_path)
    if text:
        logger.info("Extracted text via Win32 COM")
        return text

    # ---- 策略 3: antiword ----
    text = _extract_via_antiword(file_path)
    if text:
        logger.info("Extracted text via antiword")
        return text

    # ---- 策略 4: catdoc ----
    text = _extract_via_catdoc(file_path)
    if text:
        logger.info("Extracted text via catdoc")
        return text

    # ---- 策略 5: olefile 基础提取 ----
    text = _extract_via_olefile(file_path)
    if text:
        logger.info("Extracted text via olefile")
        return text

    # ---- 策略 6: 二进制原始文本抓取（兜底） ----
    text = _extract_raw_text_from_binary(file_path)
    if text:
        logger.info("Extracted text via binary raw extraction")
        return text

    # 所有方法都失败
    raise RuntimeError(
        "无法解析 .doc 文件。请先另存为 .docx 格式再上传。"
    )


def _convert_via_libreoffice(file_path: str) -> str:
    """通过 LibreOffice 将 .doc 转为 .docx 再提取"""
    try:
        output_dir = tempfile.mkdtemp()
        result = subprocess.run(
            ["soffice", "--headless", "--convert-to", "docx",
             "--outdir", output_dir, file_path],
            capture_output=True, text=True, timeout=30,
        )
        if result.returncode == 0:
            # 找到转换后的 .docx 文件
            base = os.path.splitext(os.path.basename(file_path))[0]
            converted = os.path.join(output_dir, f"{base}.docx")
            if os.path.exists(converted):
                text = extract_text_from_docx(converted)
                # 清理临时文件
                try:
                    os.remove(converted)
                    os.rmdir(output_dir)
                except Exception:
                    pass
                return text
        return ""
    except Exception as e:
        logger.debug(f"LibreOffice conversion failed: {e}")
        return ""


def _convert_via_win32com(file_path: str) -> str:
    """通过 Windows Word COM 自动化提取文本（逐段落提取，更准确）"""
    try:
        import win32com.client
        import pythoncom
        import tempfile
        pythoncom.CoInitialize()
        word = win32com.client.Dispatch("Word.Application")
        word.Visible = False
        word.DisplayAlerts = False

        # 复制到临时路径（短文件名），避免路径太长/斜杠问题
        tmp_dir = tempfile.mkdtemp()
        tmp_path = os.path.join(tmp_dir, "temp_doc.doc")
        import shutil
        shutil.copy2(file_path, tmp_path)

        doc = word.Documents.Open(tmp_path)

        lines = []
        for p in doc.Paragraphs:
            text = p.Range.Text.strip()
            if text:
                lines.append(text)

        doc.Close()
        word.Quit()
        pythoncom.CoUninitialize()
        # 清理临时文件
        try:
            os.remove(tmp_path)
            os.rmdir(tmp_dir)
        except Exception:
            pass
        logger.info(f"Win32 COM extracted {len(lines)} lines from {os.path.basename(file_path)}")
        return "\n".join(lines)
    except Exception as e:
        logger.warning(f"Win32 COM extraction failed for {os.path.basename(file_path)}: {type(e).__name__}: {e}")
        return ""


def _extract_via_antiword(file_path: str) -> str:
    """通过 antiword 命令行提取"""
    try:
        result = subprocess.run(
            ["antiword", file_path],
            capture_output=True, text=True, timeout=15,
        )
        if result.returncode == 0 and result.stdout.strip():
            return result.stdout.strip()
        return ""
    except Exception as e:
        logger.debug(f"antiword failed: {e}")
        return ""


def _extract_via_catdoc(file_path: str) -> str:
    """通过 catdoc 命令行提取"""
    try:
        result = subprocess.run(
            ["catdoc", file_path],
            capture_output=True, text=True, timeout=15,
        )
        if result.returncode == 0 and result.stdout.strip():
            return result.stdout.strip()
        return ""
    except Exception as e:
        logger.debug(f"catdoc failed: {e}")
        return ""


def _extract_via_olefile(file_path: str) -> str:
    """
    通过 olefile 从 OLE2 复合文档中提取文本
    仅能提取部分文本，适合最后兜底
    """
    try:
        import olefile
        ole = olefile.OleFileIO(file_path)
        text_parts = []

        # 尝试常见的文本流
        streams_to_try = [
            "WordDocument",
            "1Table",
            "0Table",
            "Data",
        ]
        for stream_name in streams_to_try:
            if ole.exists(stream_name):
                data = ole.openstream(stream_name).read()
                # 尝试解码为文本
                try:
                    # 先尝试 UTF-16LE (Word 常用编码)
                    decoded = data.decode("utf-16-le", errors="ignore")
                    clean = re.sub(r'[\x00-\x08\x0e-\x1f]', '', decoded)
                    if clean.strip():
                        text_parts.append(clean)
                except Exception:
                    pass

        ole.close()

        if text_parts:
            # 合并所有提取的文本
            combined = "\n".join(text_parts)
            # 仅保留包含英文字母的行
            lines = []
            for line in combined.split("\n"):
                line = line.strip()
                if line and re.search(r'[a-zA-Z]{2,}', line):
                    # 去除过长行（可能是垃圾数据）
                    if len(line) < 200:
                        lines.append(line)
            return "\n".join(lines)
        return ""
    except Exception as e:
        logger.debug(f"olefile extraction failed: {e}")
        return ""


# ============================================================
# 词汇提取（公共）
# ============================================================

def _extract_raw_text_from_binary(file_path: str) -> str:
    """
    从二进制文件中直接抓取可读文本（终极兜底策略）

    原理：.doc 文件中的文本通常以 UTF-16LE 编码存储在某段二进制块中，
    直接扫描文件二进制数据，提取连续的可读 ASCII/Unicode 序列。
    对纯英文词汇列表效果较好。
    """
    try:
        with open(file_path, "rb") as f:
            data = f.read()

        lines = []

        # 策略 A: 尝试 UTF-16LE 解码整段（Word 最常用）
        try:
            decoded = data.decode("utf-16-le", errors="ignore")
            clean = re.sub(r'[\x00-\x08\x0e-\x1f]', '', decoded)
            # 按换行分割，过滤出有意义的行
            for line in clean.split("\n"):
                line = line.strip()
                if line and re.search(r'[a-zA-Z]{2,}', line) and len(line) < 200:
                    # 排除纯二进制垃圾（行中超过 60% 是字母才算有效）
                    alpha_ratio = sum(1 for c in line if c.isalpha()) / max(len(line), 1)
                    if alpha_ratio > 0.3:
                        lines.append(line)
        except Exception:
            pass

        if len(lines) >= 5:  # 至少 5 行有效才算成功
            return "\n".join(lines)

        # 策略 B: 直接扫描 ASCII 可读区域
        lines = []
        current = []
        for byte in data:
            if 32 <= byte <= 126 or byte in (9, 10, 13):  # 可打印 ASCII
                current.append(chr(byte))
            else:
                if current:
                    chunk = "".join(current).strip()
                    if len(chunk) >= 3:  # 至少 3 个字符
                        lines.append(chunk)
                    current = []

        if current:
            chunk = "".join(current).strip()
            if len(chunk) >= 3:
                lines.append(chunk)

        # 过滤：只保留包含英文单词的行
        valid = []
        for line in lines:
            line = line.strip()
            if line and re.search(r'[a-zA-Z]{2,}', line) and len(line) < 200:
                alpha_ratio = sum(1 for c in line if c.isalpha()) / max(len(line), 1)
                if alpha_ratio > 0.3:
                    valid.append(line)

        if len(valid) >= 5:
            return "\n".join(valid)

        return ""

    except Exception as e:
        logger.debug(f"Binary raw extraction failed: {e}")
        return ""


def extract_words_from_text(text: str) -> List[str]:
    """
    从文本中智能提取词汇/短语列表

    自动检测两种格式：
    A. 带数字序号的格式（如 "1. apple"）：序号行为新条目，非序号行为延续
    B. 无序号格式（每行一个词）：每行独立作为一个条目
    """
    lines = [l.strip() for l in text.split("\n") if l.strip()]

    if not lines:
        return []

    # 检测文档是否有数字序号格式：统计以"数字+分隔符"开头的行数
    numbered_pattern = re.compile(r'^\d+\s*[.、)）]')
    cn_numbered_pattern = re.compile(r'^[①-⑩]')
    numbered_count = sum(1 for l in lines if numbered_pattern.match(l) or cn_numbered_pattern.match(l))
    has_numbering = numbered_count >= 2 and numbered_count / len(lines) >= 0.15

    # --- 分组为"条目" ---
    entries = []  # 每个元素是该条目的所有行的列表

    if has_numbering:
        # 模式 A：序号=新条目，非序号=延续
        current_lines = None
        for line in lines:
            is_new_entry = bool(numbered_pattern.match(line)) or bool(cn_numbered_pattern.match(line))
            if is_new_entry:
                if current_lines is not None:
                    entries.append(current_lines)
                current_lines = [line]
            else:
                if current_lines is not None:
                    current_lines.append(line)
                # 无前置条目时跳过
        if current_lines is not None:
            entries.append(current_lines)
    else:
        # 模式 B：每行独立
        for line in lines:
            entries.append([line])

    # --- 从每个条目中提取英文内容 ---
    words = []
    seen = set()

    for entry_lines in entries:
        if not entry_lines:
            continue

        # 合并多行为一个短语（用空格连接）
        full_text = " ".join(entry_lines)

        # 去除行首序号
        full_text = re.sub(r'^\d+\s*[.、)）]?\s*', '', full_text)
        full_text = re.sub(r'^[\(（]\d+[\)）]\s*', '', full_text)
        full_text = re.sub(r'^[①-⑩]\s*', '', full_text)

        # 去除末尾的标点符号
        full_text = re.sub(r'[。，、！？\.,!?;：;\s]+$', '', full_text)

        # 提取英文部分：保留字母、空格、连字符、撇号
        en_match = re.search(r'[a-zA-Z][a-zA-Z\-\'\s]*[a-zA-Z\']', full_text)
        if en_match:
            phrase = en_match.group(0).strip().lower()

            # 过滤：长度>=2，且包含至少一个字母
            if len(phrase) >= 2 and re.search(r'[a-zA-Z]{2,}', phrase):
                if phrase not in seen:
                    seen.add(phrase)
                    words.append(phrase)

    return words


# ============================================================
# 统一处理入口
# ============================================================

def process_file(file_path: str) -> Dict:
    """
    统一处理上传的文件（.doc 或 .docx）：
    1. 提取文本
    2. 提取词汇
    3. 调用 LLM 生成释义
    4. 存入数据库并按切片分组
    """
    filename = os.path.basename(file_path)
    ext = os.path.splitext(filename)[1].lower()

    logger.info(f"Processing file: {filename} (format: {ext})")

    # 1. 提取文本
    try:
        if ext == ".docx":
            text = extract_text_from_docx(file_path)
        else:
            text = extract_text_from_doc(file_path)
    except Exception as e:
        logger.exception(f"Text extraction failed for {filename}")
        return {"status": "error", "message": f"文件解析失败: {str(e)}"}

    logger.info(f"Extracted {len(text)} characters from {filename}")

    # 2. 提取词汇
    raw_words = extract_words_from_text(text)
    logger.info(f"Extracted {len(raw_words)} raw words from {filename}")

    if not raw_words:
        return {"status": "error", "message": "未从文件中提取到有效的英文词汇"}

    # 3. 去重
    seen = set()
    unique_words = []
    for w in raw_words:
        if w not in seen:
            seen.add(w)
            unique_words.append(w)

    # 4. 调用 LLM 生成释义
    word_data = parse_words_with_llm(unique_words)
    logger.info(f"Generated data for {len(word_data)} words")

    # 5. 存入数据库
    with get_db() as conn:
        word_ids = []
        for wd in word_data:
            # 插入或忽略已存在的词
            conn.execute(
                """INSERT OR IGNORE INTO words
                (word, pos, translation_cn, example_en, example_cn, source_file)
                VALUES (?, ?, ?, ?, ?, ?)""",
                (wd["word"], wd["pos"], wd["translation_cn"],
                 wd["example_en"], wd["example_cn"], filename),
            )
            # 获取 word_id
            row = conn.execute(
                "SELECT id FROM words WHERE word = ? AND source_file = ?",
                (wd["word"], filename),
            ).fetchone()
            if row:
                word_ids.append(row["id"])

        # 6. 按固定长度切片
        words_per_slice = settings.WORDS_PER_SLICE
        slice_count = (len(word_ids) + words_per_slice - 1) // words_per_slice

        created_slices = []
        for i in range(slice_count):
            start = i * words_per_slice
            end = min(start + words_per_slice, len(word_ids))
            slice_words = word_ids[start:end]

            # 创建切片
            cursor = conn.execute(
                """INSERT INTO slices
                (name, slice_index, words_per_slice, source_file)
                VALUES (?, ?, ?, ?)""",
                (f"{filename} - 第{i+1}组", i + 1, words_per_slice, filename),
            )
            slice_id = cursor.lastrowid

            # 关联单词
            for order, wid in enumerate(slice_words):
                conn.execute(
                    "INSERT INTO slice_words (slice_id, word_id, word_order) VALUES (?, ?, ?)",
                    (slice_id, wid, order),
                )

            created_slices.append({
                "id": slice_id,
                "slice_index": i + 1,
                "word_count": len(slice_words),
            })

    return {
        "status": "success",
        "filename": filename,
        "total_words": len(word_ids),
        "slices_count": slice_count,
        "slices": created_slices,
    }


# 向后兼容别名
process_docx_file = process_file

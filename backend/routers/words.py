"""词汇与切片管理 API"""
import os
import uuid
import logging
from fastapi import APIRouter, UploadFile, File, HTTPException
from pydantic import BaseModel
from typing import List, Optional

from backend.config import settings
from backend.database import get_db
from backend.services.parser_service import process_file

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["词汇管理"])

ALLOWED_EXTENSIONS = {".doc", ".docx"}


@router.post("/upload")
async def upload_docx(file: UploadFile = File(...)):
    """上传 .doc / .docx 词汇文件并解析"""
    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(400, "仅支持 .doc 或 .docx 文件格式")

    # 保存上传文件
    upload_dir = settings.UPLOAD_DIR
    os.makedirs(upload_dir, exist_ok=True)
    save_path = os.path.join(upload_dir, f"{uuid.uuid4()}_{file.filename}")

    content = await file.read()
    if len(content) > settings.MAX_UPLOAD_SIZE:
        raise HTTPException(400, "文件太大，最大支持 10MB")

    with open(save_path, "wb") as f:
        f.write(content)

    # 解析处理（自动识别 .doc 或 .docx）
    try:
        result = process_file(save_path)
        return result
    except Exception as e:
        logger.exception("File processing failed")
        raise HTTPException(500, f"文件处理失败: {str(e)}")


@router.get("/slices")
def list_slices():
    """获取所有切片列表"""
    with get_db() as conn:
        rows = conn.execute(
            """SELECT s.*, COUNT(sw.id) as word_count
               FROM slices s
               LEFT JOIN slice_words sw ON s.id = sw.slice_id
               GROUP BY s.id
               ORDER BY s.source_file, s.slice_index""",
        ).fetchall()
        return [dict(r) for r in rows]


@router.get("/slices/{slice_id}")
def get_slice_words(slice_id: int):
    """获取切片详情及词汇"""
    with get_db() as conn:
        slice_row = conn.execute(
            """SELECT s.*, COUNT(sw.id) as word_count
               FROM slices s
               LEFT JOIN slice_words sw ON s.id = sw.slice_id
               WHERE s.id = ?
               GROUP BY s.id""",
            (slice_id,),
        ).fetchone()

        if not slice_row:
            raise HTTPException(404, "切片不存在")

        words = conn.execute(
            """SELECT w.*
               FROM slice_words sw
               JOIN words w ON sw.word_id = w.id
               WHERE sw.slice_id = ?
               ORDER BY sw.word_order""",
            (slice_id,),
        ).fetchall()

        return {
            "slice": dict(slice_row),
            "words": [dict(w) for w in words],
        }


@router.get("/files")
def list_files():
    """获取已上传的文件列表"""
    with get_db() as conn:
        rows = conn.execute(
            """SELECT DISTINCT source_file FROM slices ORDER BY source_file"""
        ).fetchall()
        return [r["source_file"] for r in rows]


class WordUpdate(BaseModel):
    """词汇更新请求体"""
    translation_cn: Optional[str] = None
    pos: Optional[str] = None
    example_en: Optional[str] = None
    example_cn: Optional[str] = None


class BatchWordItem(BaseModel):
    """批量更新中的单个词汇项"""
    id: int
    translation_cn: Optional[str] = None
    pos: Optional[str] = None
    example_en: Optional[str] = None
    example_cn: Optional[str] = None


@router.put("/words/{word_id}")
def update_word(word_id: int, body: WordUpdate = None):
    """
    修改词汇信息（释义、词性、例句）—— 用于教师后台校正自动生成的答案
    支持 JSON body 或 query params
    """
    with get_db() as conn:
        existing = conn.execute("SELECT * FROM words WHERE id = ?", (word_id,)).fetchone()
        if not existing:
            raise HTTPException(404, "词汇不存在")

        # 支持 query params 和 JSON body 两种方式
        translation_cn = body.translation_cn if body and body.translation_cn is not None else ""
        pos = body.pos if body and body.pos is not None else ""
        example_en = body.example_en if body and body.example_en is not None else ""
        example_cn = body.example_cn if body and body.example_cn is not None else ""

        conn.execute(
            """UPDATE words SET
                translation_cn = COALESCE(NULLIF(?, ''), translation_cn),
                pos = COALESCE(NULLIF(?, ''), pos),
                example_en = COALESCE(NULLIF(?, ''), example_en),
                example_cn = COALESCE(NULLIF(?, ''), example_cn)
               WHERE id = ?""",
            (translation_cn, pos, example_en, example_cn, word_id),
        )

        updated = conn.execute("SELECT * FROM words WHERE id = ?", (word_id,)).fetchone()
        return dict(updated)


@router.put("/slices/{slice_id}/words/batch")
def batch_update_words(slice_id: int, updates: List[BatchWordItem]):
    """
    批量修改切片中词汇的释义
    """
    with get_db() as conn:
        updated = []
        for item in updates:
            wid = item.id
            translation = item.translation_cn or ""
            pos = item.pos or ""
            example_en = item.example_en or ""
            example_cn = item.example_cn or ""

            conn.execute(
                """UPDATE words SET
                    translation_cn = COALESCE(NULLIF(?, ''), translation_cn),
                    pos = COALESCE(NULLIF(?, ''), pos),
                    example_en = COALESCE(NULLIF(?, ''), example_en),
                    example_cn = COALESCE(NULLIF(?, ''), example_cn)
                   WHERE id = ?""",
                (translation, pos, example_en, example_cn, wid),
            )
            row = conn.execute("SELECT * FROM words WHERE id = ?", (wid,)).fetchone()
            if row:
                updated.append(dict(row))
        return updated


@router.delete("/slices/{slice_id}")
def delete_slice(slice_id: int):
    """删除一个切片（级联删除关联的答题记录）"""
    with get_db() as conn:
        # 先删除关联的答题明细
        conn.execute(
            "DELETE FROM quiz_answers WHERE session_id IN "
            "(SELECT id FROM quiz_sessions WHERE slice_id = ?)",
            (slice_id,),
        )
        # 再删除关联的答题会话
        conn.execute("DELETE FROM quiz_sessions WHERE slice_id = ?", (slice_id,))
        # 再删除切片-词汇关联
        conn.execute("DELETE FROM slice_words WHERE slice_id = ?", (slice_id,))
        # 最后删除切片本身
        conn.execute("DELETE FROM slices WHERE id = ?", (slice_id,))
    return {"status": "deleted", "slice_id": slice_id}

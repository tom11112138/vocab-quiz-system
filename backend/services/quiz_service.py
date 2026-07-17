"""
Quiz 测试服务
- 创建和管理答题会话
- 提交答案、智能批改
- 错题本管理（擦写机制）
"""
import json
import logging
from typing import Dict, List, Optional, Any
from datetime import datetime

from backend.database import get_db
from backend.services.llm_service import grade_answer_with_llm

logger = logging.getLogger(__name__)


def start_quiz_session(slice_id: int, direction: str) -> Dict:
    """创建一个新的答题会话"""
    with get_db() as conn:
        # 获取该切片的所有单词
        rows = conn.execute(
            """SELECT w.id, w.word, w.translation_cn, w.pos, w.example_en, w.example_cn
               FROM slice_words sw
               JOIN words w ON sw.word_id = w.id
               WHERE sw.slice_id = ?
               ORDER BY sw.word_order""",
            (slice_id,),
        ).fetchall()

        if not rows:
            return {"error": "该切片没有词汇"}

        words = [dict(r) for r in rows]

        # 创建会话
        cursor = conn.execute(
            """INSERT INTO quiz_sessions
            (slice_id, direction, total_questions, current_index)
            VALUES (?, ?, ?, 0)""",
            (slice_id, direction, len(words)),
        )
        session_id = cursor.lastrowid

    return {
        "session_id": session_id,
        "total": len(words),
        "current_index": 0,
        "direction": direction,
        "first_word": {
            "id": words[0]["id"],
            "word": words[0]["word"],
            "translation_cn": words[0]["translation_cn"],
            "pos": words[0]["pos"],
            "example_en": words[0]["example_en"],
            "example_cn": words[0]["example_cn"],
        }
    }


def submit_answer(session_id: int, user_answer: str) -> Dict:
    """提交一个答案并返回批改结果"""
    with get_db() as conn:
        # 获取会话信息
        session = conn.execute(
            "SELECT * FROM quiz_sessions WHERE id = ?", (session_id,)
        ).fetchone()

        if not session:
            return {"error": "会话不存在"}
        if session["completed"]:
            return {"error": "会话已结束"}

        direction = session["direction"]
        current_index = session["current_index"]
        slice_id = session["slice_id"]

        # 获取当前题目
        row = conn.execute(
            """SELECT w.id, w.word, w.translation_cn, w.pos, w.example_en, w.example_cn
               FROM slice_words sw
               JOIN words w ON sw.word_id = w.id
               WHERE sw.slice_id = ?
               ORDER BY sw.word_order
               LIMIT 1 OFFSET ?""",
            (slice_id, current_index),
        ).fetchone()

        if not row:
            # 已完成的回退
            conn.execute(
                "UPDATE quiz_sessions SET completed = 1, completed_at = ? WHERE id = ?",
                (datetime.now().isoformat(), session_id),
            )
            return {"error": "没有更多题目", "completed": True}

        word = dict(row)

        # 构造题目文本
        if direction == "en2cn":
            question = word["word"]
            correct_answer = word["translation_cn"]
        else:
            question = word["translation_cn"]
            correct_answer = word["word"]

        # LLM 智能批改
        grading = grade_answer_with_llm(
            question=question,
            user_answer=user_answer,
            correct_answer=correct_answer,
            direction=direction,
        )

        is_correct = grading.get("is_correct", False)
        feedback = grading.get("feedback", "")

        # 记录答题
        conn.execute(
            """INSERT INTO quiz_answers
            (session_id, word_id, user_answer, correct_answer, is_correct, llm_feedback)
            VALUES (?, ?, ?, ?, ?, ?)""",
            (session_id, word["id"], user_answer, correct_answer, 1 if is_correct else 0, feedback),
        )

        # 更新会话统计
        if is_correct:
            conn.execute(
                "UPDATE quiz_sessions SET correct_count = correct_count + 1 WHERE id = ?",
                (session_id,),
            )
        else:
            conn.execute(
                "UPDATE quiz_sessions SET wrong_count = wrong_count + 1 WHERE id = ?",
                (session_id,),
            )

        # 错题本管理
        if not is_correct:
            _add_to_wrong_book(conn, word["id"])
        else:
            _update_wrong_book_correct(conn, word["id"])

        # 推进到下一题
        next_index = current_index + 1
        total = session["total_questions"]
        is_completed = next_index >= total

        if is_completed:
            conn.execute(
                "UPDATE quiz_sessions SET current_index = ?, completed = 1, completed_at = ? WHERE id = ?",
                (next_index, datetime.now().isoformat(), session_id),
            )
        else:
            conn.execute(
                "UPDATE quiz_sessions SET current_index = ? WHERE id = ?",
                (next_index, session_id),
            )

        # 获取下一题（如果有）
        next_word = None
        if not is_completed:
            next_row = conn.execute(
                """SELECT w.id, w.word, w.translation_cn, w.pos, w.example_en, w.example_cn
                   FROM slice_words sw
                   JOIN words w ON sw.word_id = w.id
                   WHERE sw.slice_id = ?
                   ORDER BY sw.word_order
                   LIMIT 1 OFFSET ?""",
                (slice_id, next_index),
            ).fetchone()
            if next_row:
                next_word = dict(next_row)

    return {
        "is_correct": is_correct,
        "feedback": feedback,
        "correct_answer": correct_answer,
        "current_index": next_index,
        "total": total,
        "completed": is_completed,
        "next_word": next_word,
        "progress": {
            "correct": session["correct_count"] + (1 if is_correct else 0),
            "wrong": session["wrong_count"] + (0 if is_correct else 1),
            "total": total,
        },
    }


def _add_to_wrong_book(conn, word_id: int):
    """将单词加入错题本"""
    existing = conn.execute(
        "SELECT * FROM wrong_book WHERE word_id = ?", (word_id,)
    ).fetchone()
    now = datetime.now().isoformat()

    if existing:
        conn.execute(
            """UPDATE wrong_book
               SET error_count = error_count + 1,
                   consecutive_correct = 0,
                   status = 'learning',
                   last_wrong_at = ?
               WHERE word_id = ?""",
            (now, word_id),
        )
    else:
        conn.execute(
            """INSERT INTO wrong_book
            (word_id, error_count, consecutive_correct, status, last_wrong_at)
            VALUES (?, 1, 0, 'learning', ?)""",
            (word_id, now),
        )


def _update_wrong_book_correct(conn, word_id: int):
    """更新错题本：答对时减少错误计数"""
    existing = conn.execute(
        "SELECT * FROM wrong_book WHERE word_id = ?", (word_id,)
    ).fetchone()
    if not existing:
        return

    now = datetime.now().isoformat()
    new_consecutive = existing["consecutive_correct"] + 1
    new_error_count = existing["error_count"] - 1

    if new_error_count <= 0 or new_consecutive >= 2:
        # 已掌握：标记为 mastered
        conn.execute(
            """UPDATE wrong_book
               SET consecutive_correct = ?,
                   error_count = 0,
                   status = 'mastered',
                   last_correct_at = ?
               WHERE word_id = ?""",
            (new_consecutive, now, word_id),
        )
    else:
        conn.execute(
            """UPDATE wrong_book
               SET error_count = ?,
                   consecutive_correct = ?,
                   last_correct_at = ?
               WHERE word_id = ?""",
            (new_error_count, new_consecutive, now, word_id),
        )


def get_wrong_book() -> List[Dict]:
    """获取错题本列表"""
    with get_db() as conn:
        rows = conn.execute(
            """SELECT wb.*, w.word, w.pos, w.translation_cn, w.example_en, w.example_cn
               FROM wrong_book wb
               JOIN words w ON wb.word_id = w.id
               WHERE wb.status = 'learning'
               ORDER BY wb.error_count DESC, wb.last_wrong_at DESC""",
        ).fetchall()
        return [dict(r) for r in rows]


def get_mastered_words() -> List[Dict]:
    """获取已掌握的词汇"""
    with get_db() as conn:
        rows = conn.execute(
            """SELECT wb.*, w.word, w.pos, w.translation_cn, w.example_en, w.example_cn
               FROM wrong_book wb
               JOIN words w ON wb.word_id = w.id
               WHERE wb.status = 'mastered'
               ORDER BY wb.last_correct_at DESC""",
        ).fetchall()
        return [dict(r) for r in rows]


def review_wrong_word(word_id: int, user_answer: str) -> Dict:
    """
    错题重测：
    答对 -> 错误计数 -1，连续正确 +1
    答错 -> 错误计数 +1，连续正确归零
    """
    with get_db() as conn:
        # 获取单词信息
        word = conn.execute(
            "SELECT * FROM words WHERE id = ?", (word_id,)
        ).fetchone()
        if not word:
            return {"error": "单词不存在"}

        wrong_entry = conn.execute(
            "SELECT * FROM wrong_book WHERE word_id = ?", (word_id,)
        ).fetchone()

        if not wrong_entry:
            return {"error": "该词不在错题本中"}

        # 构造题目（随机方向）
        direction = "en2cn"
        question = word["word"]
        correct_answer = word["translation_cn"]

        # LLM 批改
        grading = grade_answer_with_llm(
            question=question,
            user_answer=user_answer,
            correct_answer=correct_answer,
            direction=direction,
        )

        is_correct = grading.get("is_correct", False)

        if is_correct:
            _update_wrong_book_correct(conn, word_id)
        else:
            _add_to_wrong_book(conn, word_id)

    return {
        "is_correct": is_correct,
        "feedback": grading.get("feedback", ""),
        "correct_answer": correct_answer,
    }


def get_session_result(session_id: int) -> Dict:
    """获取答题结果统计"""
    with get_db() as conn:
        session = conn.execute(
            "SELECT * FROM quiz_sessions WHERE id = ?", (session_id,)
        ).fetchone()
        if not session:
            return {"error": "会话不存在"}

        answers = conn.execute(
            """SELECT qa.*, w.word, w.pos, w.translation_cn
               FROM quiz_answers qa
               JOIN words w ON qa.word_id = w.id
               WHERE qa.session_id = ?
               ORDER BY qa.answered_at""",
            (session_id,),
        ).fetchall()

        return {
            "session": dict(session),
            "answers": [dict(a) for a in answers],
        }


def get_all_telemetry(limit: int = 50) -> List[Dict]:
    """获取 LLM 调用链路数据"""
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM llm_telemetry ORDER BY created_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]

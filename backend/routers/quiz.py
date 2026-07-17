"""答题与错题本 API"""
import logging
from fastapi import APIRouter, HTTPException, Query

from backend.services.quiz_service import (
    start_quiz_session,
    submit_answer,
    get_wrong_book,
    get_mastered_words,
    review_wrong_word,
    get_session_result,
    get_all_telemetry,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["答题测试"])


@router.post("/quiz/start")
def api_start_quiz(slice_id: int, direction: str = Query("en2cn", regex="^(en2cn|cn2en)$")):
    """开始新一轮答题"""
    result = start_quiz_session(slice_id, direction)
    if "error" in result:
        raise HTTPException(400, result["error"])
    return result


@router.post("/quiz/submit")
def api_submit_answer(session_id: int, user_answer: str = Query(...)):
    """提交答案"""
    result = submit_answer(session_id, user_answer)
    if "error" in result:
        raise HTTPException(400, result["error"])
    return result


@router.get("/quiz/result/{session_id}")
def api_get_result(session_id: int):
    """获取答题结果"""
    result = get_session_result(session_id)
    if "error" in result:
        raise HTTPException(404, result["error"])
    return result


@router.get("/wrong-book")
def api_get_wrong_book():
    """获取错题本"""
    return get_wrong_book()


@router.get("/wrong-book/mastered")
def api_get_mastered():
    """获取已掌握词汇"""
    return get_mastered_words()


@router.post("/wrong-book/review")
def api_review_wrong(word_id: int, user_answer: str = Query(...)):
    """错题重测"""
    result = review_wrong_word(word_id, user_answer)
    if "error" in result:
        raise HTTPException(400, result["error"])
    return result


@router.get("/admin/telemetry")
def api_get_telemetry(limit: int = Query(50, le=200)):
    """[管理员] 查看 LLM 调用链路数据"""
    return get_all_telemetry(limit)

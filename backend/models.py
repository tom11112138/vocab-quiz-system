"""Pydantic API 数据模型"""
from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime


class WordOut(BaseModel):
    id: int
    word: str
    pos: str
    translation_cn: str
    example_en: str
    example_cn: str

    class Config:
        from_attributes = True


class SliceOut(BaseModel):
    id: int
    name: str
    slice_index: int
    words_per_slice: int
    source_file: str
    word_count: int = 0
    created_at: Optional[str] = ""


class SliceWordsOut(BaseModel):
    slice: SliceOut
    words: List[WordOut]


class QuizStartRequest(BaseModel):
    slice_id: int
    direction: str = Field(default="en2cn", pattern="^(en2cn|cn2en)$")


class QuizSubmitRequest(BaseModel):
    session_id: int
    user_answer: str


class QuizAnswerOut(BaseModel):
    id: int
    word: WordOut
    user_answer: str
    is_correct: bool
    llm_feedback: str
    answered_at: Optional[str] = ""


class QuizSessionOut(BaseModel):
    id: int
    slice_id: Optional[int]
    direction: str
    total_questions: int
    correct_count: int
    wrong_count: int
    completed: bool
    current_index: int
    started_at: Optional[str] = ""


class WrongBookOut(BaseModel):
    id: int
    word: WordOut
    error_count: int
    consecutive_correct: int
    status: str
    last_wrong_at: Optional[str] = ""
    last_correct_at: Optional[str] = ""


class WrongBookReviewRequest(BaseModel):
    word_id: int
    user_answer: str


class LLMTelemetryOut(BaseModel):
    id: int
    endpoint: str
    response_time_ms: int
    token_usage_input: int
    token_usage_output: int
    retry_count: int
    success: bool
    error_message: str
    created_at: Optional[str] = ""

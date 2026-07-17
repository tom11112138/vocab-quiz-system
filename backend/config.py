"""应用配置文件 - 支持环境变量覆盖"""
import os

class Settings:
    # 数据库
    DATABASE_PATH: str = os.getenv("DATABASE_PATH", "data/vocab_quiz.db")

    # LLM 配置 (OpenAI 兼容接口)
    LLM_ENABLED: bool = os.getenv("LLM_ENABLED", "false").lower() == "true"
    LLM_API_KEY: str = os.getenv("LLM_API_KEY", "")
    LLM_API_BASE: str = os.getenv("LLM_API_BASE", "https://api.openai.com/v1")
    LLM_MODEL: str = os.getenv("LLM_MODEL", "gpt-4o-mini")

    # 切片配置
    WORDS_PER_SLICE: int = int(os.getenv("WORDS_PER_SLICE", "15"))

    # 服务器
    HOST: str = os.getenv("HOST", "0.0.0.0")
    PORT: int = int(os.getenv("PORT", "8000"))

    # 文件上传
    UPLOAD_DIR: str = os.getenv("UPLOAD_DIR", "uploads")
    MAX_UPLOAD_SIZE: int = 10 * 1024 * 1024  # 10MB


settings = Settings()

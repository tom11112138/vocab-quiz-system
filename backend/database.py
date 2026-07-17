"""数据库初始化与管理 - SQLite"""
import sqlite3
import os
from contextlib import contextmanager
from backend.config import settings


def get_db_path() -> str:
    """获取数据库文件绝对路径"""
    path = settings.DATABASE_PATH
    if not os.path.isabs(path):
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        path = os.path.join(base, path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    return path


@contextmanager
def get_db():
    """数据库连接上下文管理器"""
    conn = sqlite3.connect(get_db_path())
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    """初始化所有数据库表"""
    with get_db() as conn:
        conn.executescript("""
        -- 词汇表
        CREATE TABLE IF NOT EXISTS words (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            word        TEXT    NOT NULL,
            pos         TEXT    DEFAULT '',            -- 词性
            translation_cn  TEXT NOT NULL DEFAULT '',  -- 中文释义
            example_en  TEXT    DEFAULT '',            -- 英文例句
            example_cn  TEXT    DEFAULT '',            -- 例句翻译
            source_file TEXT    DEFAULT '',            -- 来源文件名
            created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(word, source_file)
        );

        -- 切片表
        CREATE TABLE IF NOT EXISTS slices (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            name            TEXT    DEFAULT '',
            slice_index     INTEGER NOT NULL,          -- 第几页
            words_per_slice INTEGER DEFAULT 15,
            source_file     TEXT    DEFAULT '',
            created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        -- 切片-词汇 关联表
        CREATE TABLE IF NOT EXISTS slice_words (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            slice_id    INTEGER NOT NULL,
            word_id     INTEGER NOT NULL,
            word_order  INTEGER DEFAULT 0,
            FOREIGN KEY (slice_id) REFERENCES slices(id) ON DELETE CASCADE,
            FOREIGN KEY (word_id)  REFERENCES words(id)  ON DELETE CASCADE
        );

        -- 答题会话表
        CREATE TABLE IF NOT EXISTS quiz_sessions (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            slice_id        INTEGER,
            direction       TEXT    NOT NULL,          -- 'en2cn' 或 'cn2en'
            total_questions INTEGER DEFAULT 0,
            correct_count   INTEGER DEFAULT 0,
            wrong_count     INTEGER DEFAULT 0,
            completed       INTEGER DEFAULT 0,         -- 0:进行中 1:已完成
            current_index   INTEGER DEFAULT 0,         -- 当前答题进度
            started_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            completed_at    TIMESTAMP,
            FOREIGN KEY (slice_id) REFERENCES slices(id)
        );

        -- 答题明细表
        CREATE TABLE IF NOT EXISTS quiz_answers (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id      INTEGER NOT NULL,
            word_id         INTEGER NOT NULL,
            user_answer     TEXT    DEFAULT '',
            correct_answer  TEXT    DEFAULT '',
            is_correct      INTEGER DEFAULT 0,         -- 0:错误 1:正确
            llm_feedback    TEXT    DEFAULT '',         -- LLM 批改反馈
            answered_at     TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (session_id) REFERENCES quiz_sessions(id) ON DELETE CASCADE,
            FOREIGN KEY (word_id)    REFERENCES words(id)
        );

        -- 错题本表（带擦写机制）
        CREATE TABLE IF NOT EXISTS wrong_book (
            id                  INTEGER PRIMARY KEY AUTOINCREMENT,
            word_id             INTEGER NOT NULL UNIQUE,
            error_count         INTEGER DEFAULT 1,     -- 累计错误次数
            consecutive_correct INTEGER DEFAULT 0,     -- 连续正确次数
            status              TEXT    DEFAULT 'learning',  -- 'learning' | 'mastered'
            last_wrong_at       TIMESTAMP,
            last_correct_at     TIMESTAMP,
            created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (word_id) REFERENCES words(id) ON DELETE CASCADE
        );

        -- LLM 调用链路追踪表
        CREATE TABLE IF NOT EXISTS llm_telemetry (
            id                  INTEGER PRIMARY KEY AUTOINCREMENT,
            endpoint            TEXT    DEFAULT '',     -- 调用的功能点
            request_payload     TEXT    DEFAULT '',     -- 请求内容（前500字符）
            response_text       TEXT    DEFAULT '',     -- 响应内容（前500字符）
            response_time_ms    INTEGER DEFAULT 0,     -- 响应耗时(毫秒)
            token_usage_input   INTEGER DEFAULT 0,
            token_usage_output  INTEGER DEFAULT 0,
            retry_count         INTEGER DEFAULT 0,
            success             INTEGER DEFAULT 1,
            error_message       TEXT    DEFAULT '',
            created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        -- 应用设置表 (key-value)
        CREATE TABLE IF NOT EXISTS app_settings (
            key         TEXT PRIMARY KEY,
            value       TEXT NOT NULL DEFAULT ''
        );

        -- 插入默认设置
        INSERT OR IGNORE INTO app_settings (key, value) VALUES ('llm_enabled', 'false');
        INSERT OR IGNORE INTO app_settings (key, value) VALUES ('llm_api_key', '');
        INSERT OR IGNORE INTO app_settings (key, value) VALUES ('llm_api_base', 'https://api.openai.com/v1');
        INSERT OR IGNORE INTO app_settings (key, value) VALUES ('llm_model', 'gpt-4o-mini');
        """)

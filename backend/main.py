"""词汇智能切片背诵与测试系统 - FastAPI 主入口"""
import os
import sys
import logging
from pathlib import Path
from pydantic import BaseModel
from typing import Optional, Dict

# 确保项目根目录在 sys.path 中
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

from backend.config import settings
from backend.database import init_db, get_db
from backend.routers import words, quiz

# 配置日志
# 确保日志目录存在
log_dir = project_root / "logs"
log_dir.mkdir(exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(str(log_dir / "app.log"), encoding="utf-8"),
    ],
)
logger = logging.getLogger(__name__)

# 创建 FastAPI 应用
app = FastAPI(
    title="VocabQuiz - 词汇智能切片背诵与测试系统",
    description="多端响应式词汇智能切片背诵与测试系统 - 支持 .docx 上传、切片分组、双向测试、智能批改、错题本",
    version="1.0.0",
)

# CORS 配置
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 注册 API 路由
app.include_router(words.router)
app.include_router(quiz.router)


@app.on_event("startup")
def startup():
    """服务启动时初始化"""
    # 创建必要的目录
    os.makedirs("data", exist_ok=True)
    os.makedirs("uploads", exist_ok=True)
    os.makedirs("logs", exist_ok=True)
    # 初始化数据库
    init_db()
    logger.info("Database initialized successfully")
    logger.info(f"LLM mode: {'REAL (OpenAI)' if settings.LLM_ENABLED else 'MOCK (built-in)'}")
    logger.info(f"Words per slice: {settings.WORDS_PER_SLICE}")


@app.get("/api/health")
def health():
    """健康检查"""
    # 同时检查数据库中是否有 LLM 配置
    llm_enabled_db = False
    with get_db() as conn:
        row = conn.execute("SELECT value FROM app_settings WHERE key = 'llm_enabled'").fetchone()
        if row and row["value"].lower() == "true":
            llm_enabled_db = True
    return {
        "status": "ok",
        "llm_mode": "real" if (settings.LLM_ENABLED or llm_enabled_db) else "mock",
    }


# ============================================================
# 应用设置 API
# ============================================================

class SettingsUpdate(BaseModel):
    llm_enabled: Optional[bool] = None
    llm_api_key: Optional[str] = None
    llm_api_base: Optional[str] = None
    llm_model: Optional[str] = None


@app.get("/api/settings")
def get_settings():
    """获取所有应用设置"""
    with get_db() as conn:
        rows = conn.execute("SELECT key, value FROM app_settings").fetchall()
        result = {r["key"]: r["value"] for r in rows}
        # 对环境变量中的设置也做合并
        if settings.LLM_API_KEY and not result.get("llm_api_key"):
            result["llm_api_key"] = settings.LLM_API_KEY
        if settings.LLM_API_BASE and not result.get("llm_api_base"):
            result["llm_api_base"] = settings.LLM_API_BASE
        if settings.LLM_MODEL and not result.get("llm_model"):
            result["llm_model"] = settings.LLM_MODEL
        # llm_enabled 只要有一方开启就算开启
        env_enabled = settings.LLM_ENABLED
        db_enabled = result.get("llm_enabled", "false").lower() == "true"
        result["llm_enabled"] = "true" if (env_enabled or db_enabled) else "false"
        result["env_llm_enabled"] = "true" if env_enabled else "false"
        return result


@app.put("/api/settings")
def update_settings(body: SettingsUpdate):
    """更新应用设置（保存到数据库）"""
    with get_db() as conn:
        if body.llm_enabled is not None:
            conn.execute("INSERT OR REPLACE INTO app_settings (key, value) VALUES ('llm_enabled', ?)",
                         ("true" if body.llm_enabled else "false",))
        if body.llm_api_key is not None:
            conn.execute("INSERT OR REPLACE INTO app_settings (key, value) VALUES ('llm_api_key', ?)",
                         (body.llm_api_key,))
        if body.llm_api_base is not None:
            conn.execute("INSERT OR REPLACE INTO app_settings (key, value) VALUES ('llm_api_base', ?)",
                         (body.llm_api_base,))
        if body.llm_model is not None:
            conn.execute("INSERT OR REPLACE INTO app_settings (key, value) VALUES ('llm_model', ?)",
                         (body.llm_model,))
    return get_settings()


@app.post("/api/settings/test-llm")
def test_llm_connection():
    """测试 LLM 连接是否可用"""
    from backend.services.llm_service import parse_words_with_llm
    try:
        result = parse_words_with_llm(["hello", "world"])
        if result and len(result) == 2:
            return {"status": "ok", "message": f"连接成功！已生成 {len(result)} 个词的释义", "sample": result[0]}
        else:
            return {"status": "error", "message": "API 返回了意外的结果"}
    except Exception as e:
        return {"status": "error", "message": f"连接失败: {str(e)}"}


# ============================================================
# 挂载前端静态文件
# ============================================================
# 提供根路径的 index.html 访问
static_dir = project_root / "static"
templates_dir = project_root / "templates"

if static_dir.exists():
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")


@app.get("/")
def serve_frontend():
    """提供前端主页"""
    index_path = templates_dir / "index.html"
    if index_path.exists():
        from fastapi.responses import HTMLResponse
        html = index_path.read_text(encoding="utf-8")
        return HTMLResponse(content=html)
    return {"message": "Frontend not built yet. Run the backend with templates/index.html"}


if __name__ == "__main__":
    uvicorn.run(
        "backend.main:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=True,
        log_level="info",
    )

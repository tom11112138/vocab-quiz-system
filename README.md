# 📚 VocabQuiz - 词汇智能切片背诵与测试系统

多端响应式词汇智能切片背诵与测试系统。支持上传 `.docx` 文件，自动提取词汇、切片分组、双向测试（英译汉/汉译英）、智能批改、错题本（擦写机制），以及 LLM 调用链路追踪。

## 功能特性

### ✅ 核心功能
- **📤 上传解析**：上传 `.docx` 词汇文件，自动提取纯英文词汇列表
- **🔪 切片分组**：按固定长度（默认 15 词）自动分页，便于按组背诵
- **🔄 双向测试**：支持英译汉 / 汉译英两种测试方向
- **🤖 智能批改**：内置 Mock 词库（无需 API Key）或接入 OpenAI 兼容 API 进行语义级批改
- **📕 动态错题本**：
  - 答错自动入库，错误次数 +1
  - 答对则错误次数 -1
  - 连续正确 2 次或错误归零 → 标记为"已掌握"
- **📊 结果统计**：测试完成后查看得分率、正确/错误明细
- **📡 LLM 链路追踪**：记录每次 API 调用的耗时、Token 消耗、重试次数（隐藏管理页面查看）

### 📱 多端适配
- **Mobile-first** 响应式设计，手机、平板、桌面皆可获得完美体验
- 底部固定导航、沉浸式答题界面
- 支持键盘 Enter / 移动端虚拟键盘提交
- 自动聚焦输入框，1.5 秒自动跳转下一题

## 快速启动

### 方式一：Docker 一键部署（推荐）

```bash
# 1. 克隆项目
cd vocab-quiz-system

# 2. 启动（默认 Mock LLM 模式，无需 API Key）
docker-compose up -d

# 3. 打开浏览器访问
# http://localhost:8000
```

### 方式二：本地 Python 运行

```bash
# 1. 安装依赖
pip install -r requirements.txt

# 2. 启动服务（默认 Mock LLM 模式）
python -m backend.main

# 3. 打开浏览器访问
# http://localhost:8000
```

### 方式三：启用真实 LLM（可选）

编辑 `docker-compose.yml`，取消注释并填写 LLM 相关环境变量：

```yaml
environment:
  - LLM_ENABLED=true
  - LLM_API_KEY=sk-your-key-here
  - LLM_API_BASE=https://api.openai.com/v1  # 支持任意 OpenAI 兼容接口
  - LLM_MODEL=gpt-4o-mini
```

或通过环境变量启动：

```bash
LLM_ENABLED=true LLM_API_KEY=sk-xxx python -m backend.main
```

## 项目结构

```
vocab-quiz-system/
├── backend/
│   ├── __init__.py
│   ├── main.py              # FastAPI 主入口
│   ├── config.py            # 环境变量配置
│   ├── database.py          # SQLite 数据库初始化
│   ├── models.py            # Pydantic 数据模型
│   ├── routers/
│   │   ├── __init__.py
│   │   ├── words.py         # 词汇/切片管理 API
│   │   └── quiz.py          # 答题/错题本 API
│   └── services/
│       ├── __init__.py
│       ├── llm_service.py   # LLM 服务（Mock + OpenAI）
│       ├── parser_service.py # .docx 解析服务
│       └── quiz_service.py  # 答题/错题本逻辑
├── static/
│   ├── css/
│   │   └── style.css        # 响应式样式
│   └── js/
│       └── app.js           # SPA 前端逻辑
├── templates/
│   └── index.html           # 主页面
├── data/                    # SQLite 数据库（自动创建）
├── uploads/                 # 上传文件存储
├── logs/                    # 应用日志
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
└── README.md
```

## 数据库设计

| 表名 | 说明 |
|------|------|
| `words` | 词汇表（单词、词性、中文释义、例句） |
| `slices` | 切片分组表 |
| `slice_words` | 切片-词汇关联表 |
| `quiz_sessions` | 答题会话表 |
| `quiz_answers` | 答题明细表 |
| `wrong_book` | 错题本（支持擦写机制） |
| `llm_telemetry` | LLM 调用链路追踪表 |

## API 接口一览

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/upload` | 上传 .docx 文件 |
| GET | `/api/slices` | 获取所有切片列表 |
| GET | `/api/slices/{id}` | 获取切片详情及词汇 |
| POST | `/api/quiz/start` | 开始测试 |
| POST | `/api/quiz/submit` | 提交答案 |
| GET | `/api/quiz/result/{id}` | 获取测试结果 |
| GET | `/api/wrong-book` | 获取错题本 |
| POST | `/api/wrong-book/review` | 错题重测 |
| GET | `/api/admin/telemetry` | LLM 调用链路数据 |

## 管理员功能

快速连击 5 次顶部标题栏的「VocabQuiz」文字，即可打开管理员控制台，查看：

- LLM API 调用的耗时、Token 消耗
- 重试次数与成功率
- 成本估算

## Tech Stack

- **Backend**: Python 3.12 + FastAPI + SQLite
- **Frontend**: Vanilla HTML5 + CSS3 + JavaScript (单页应用，零依赖)
- **Container**: Docker + docker-compose
- **LLM**: OpenAI 兼容接口 / 内置 Mock 词库

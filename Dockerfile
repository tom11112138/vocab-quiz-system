FROM python:3.12-slim

# 安装系统依赖（含 LibreOffice 用于 .doc 解析）
RUN apt-get update && apt-get install -y --no-install-recommends \
    libreoffice-writer \
    antiword \
    catdoc \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# 安装 Python 依赖
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 复制代码
COPY . .

# 创建必要目录
RUN mkdir -p data uploads logs

# 暴露端口
EXPOSE 8000

# 启动命令（默认使用 Mock LLM 模式）
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]

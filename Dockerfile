# 法律案件办理 Agent —— 镜像构建
#
# 注意：构建上下文必须是 ai-career 根目录（本项目复用 02/04/08 的法条库、计算引擎、文书引擎）
#   docker build -f Dockerfile -t legal-agent .
#   docker run -p 8005:8005 -e DEEPSEEK_API_KEY=sk-xxx legal-agent

FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# 依赖层（单独一层，改代码不用重装）
COPY 05-legal-agent/requirements.txt /app/05-legal-agent/requirements.txt
RUN pip install -r /app/05-legal-agent/requirements.txt

# 复用的兄弟项目：法条库 / 计算引擎 / 文书引擎
COPY 02-legal-eval /app/02-legal-eval
COPY 04-labor-calc /app/04-labor-calc
COPY 08-lawfirm /app/08-lawfirm

# 应用本体
COPY 05-legal-agent /app/05-legal-agent

WORKDIR /app/05-legal-agent
ENV LEGAL_ROOT=/app \
    PORT=8005

EXPOSE 8005
CMD ["sh", "-c", "uvicorn server:app --host 0.0.0.0 --port ${PORT}"]

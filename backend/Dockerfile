FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONIOENCODING=utf-8

WORKDIR /app/backend

RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1 libglib2.0-0 poppler-utils \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/ ./

EXPOSE 5001

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:5001/', timeout=3)" || exit 1

CMD ["python", "-u", "-B", "-c", "import app; from db.database import db; from services.agent.agent_scheduler import AgentScheduler; a = app.create_app(); ctx = a.app_context(); ctx.push(); db.create_all(); AgentScheduler(a).start(); a.run(debug=False, use_reloader=False, host='0.0.0.0', port=5001)"]

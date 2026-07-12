FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    STREAMLIT_BROWSER_GATHER_USAGE_STATS=false

WORKDIR /app

COPY pyproject.toml README.md ./
COPY config ./config
COPY src ./src

RUN pip install --no-cache-dir .
RUN mkdir -p data/raw data/processed data/reports

EXPOSE 8501

CMD ["streamlit", "run", "src/qros/dashboard/app.py", "--server.address=0.0.0.0", "--server.headless=true"]

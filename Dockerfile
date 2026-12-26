FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PORT=8000 DATABASE_PATH=/data/twiggy.db
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home --uid 10001 twiggy && mkdir /data && chown twiggy:twiggy /data
COPY --chown=twiggy:twiggy app ./app
COPY --chown=twiggy:twiggy data ./data
COPY --chown=twiggy:twiggy web ./web
COPY --chown=twiggy:twiggy scripts ./scripts
COPY --chown=twiggy:twiggy eval_results.json ./eval_results.json
USER twiggy
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request,os;urllib.request.urlopen('http://127.0.0.1:'+os.environ.get('PORT','8000')+'/health')"
CMD ["sh","-c","exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]

FROM python:3.12-slim
WORKDIR /app
COPY . .
ENV PYTHONUNBUFFERED=1 PYTHONPATH=/app
EXPOSE 8000
CMD ["python", "-m", "shelfready", "serve", "--host", "0.0.0.0", "--port", "8000"]

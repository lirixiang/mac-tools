# ─── 前端构建 ───
FROM node:22-alpine AS frontend
WORKDIR /build
COPY src/frontend/package.json src/frontend/package-lock.json ./
RUN npm ci
COPY src/frontend/ ./
RUN npm run build

# ─── 运行 ───
FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1

COPY pyproject.toml ./
COPY src/ ./src/
RUN pip install --no-cache-dir .

COPY --from=frontend /build/dist ./src/frontend/dist
COPY SweetNothings.db ./

EXPOSE 8765
CMD ["python", "-m", "src.cli.main", "serve", "--no-open", "--listen", "0.0.0.0", "--port", "8765"]

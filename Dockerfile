# Face sign-in assets (runtime + models), pinned by sha256; a failed download
# fails the build, so the running version stays live (scripts/fetch_face_assets.py).
FROM python:3.12-slim AS face-assets
WORKDIR /build
COPY scripts/fetch_face_assets.py scripts/fetch_face_assets.py
RUN pip install --no-cache-dir onnx==1.23.2 && python scripts/fetch_face_assets.py --out /build/vendor --strict

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 DEBUG=0
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
COPY --from=face-assets /build/vendor /app/static/face/vendor
# collectstatic only reads static files; build-time flags never reach the runtime image.
RUN python scripts/build_styles.py --check && DEBUG=1 SECRET_KEY=build-only-collectstatic python manage.py collectstatic --noinput && useradd --create-home app && chown -R app:app /app
USER app
EXPOSE 8000
CMD ["bash", "start.sh"]

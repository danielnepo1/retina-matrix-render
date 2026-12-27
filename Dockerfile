FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    RETINA_APP=/app \
    RETINA_HOME=/tmp/retina-home \
    PORT=10000 \
    OPENBLAS_NUM_THREADS=1 \
    OMP_NUM_THREADS=1

ARG RETINA_REPO=https://github.com/danielnepo1/retinitis-pigmentosa
ARG RETINA_COMMIT=b4cdda40f14c38fd26f807b696f5c5aceff90840

WORKDIR /app

# Exact commit via GitHub tarball (no git needed). Integrity checked against the frozen edition.
RUN python -c "import urllib.request; urllib.request.urlretrieve('${RETINA_REPO}/archive/${RETINA_COMMIT}.tar.gz', '/tmp/src.tar.gz')" \
 && tar -xzf /tmp/src.tar.gz -C /app --strip-components=1 \
 && rm /tmp/src.tar.gz \
 && sha256sum -c --quiet migration/edition.sha256 \
 && pip install --no-cache-dir -r retina_matrix/requirements.txt \
 && rm -rf /root/.cache /tmp/*

COPY render_entrypoint.py /app/render_entrypoint.py

RUN useradd --system --uid 10001 --no-create-home retina \
 && mkdir -p /tmp/retina-home \
 && chown retina /tmp/retina-home \
 && chmod -R a+rX /app

USER retina

EXPOSE 10000

ENTRYPOINT ["python", "-B", "/app/render_entrypoint.py"]

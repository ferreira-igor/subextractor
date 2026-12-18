
# syntax=docker/dockerfile:1.7

# ============================================================
# Build arguments
# ============================================================

ARG PYTHON_IMAGE=python:3.12-slim-trixie
ARG VOBSUB2SRT_COMMIT=3c125d768d8ae485a0837b7656a89ded7e712615


# ============================================================
# Stage 1: Build VobSub2SRT
# ============================================================

FROM ${PYTHON_IMAGE} AS vobsub2srt-build

ARG VOBSUB2SRT_COMMIT

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        build-essential \
        cmake \
        git \
        libtesseract-dev \
        libtiff-dev \
        pkg-config \
    && rm -rf /var/lib/apt/lists/*

RUN git init /build/vobsub2srt \
    && git -C /build/vobsub2srt fetch --depth 1 \
        https://github.com/ferreira-igor/VobSub2SRT.git \
        ${VOBSUB2SRT_COMMIT} \
    && git -C /build/vobsub2srt checkout --detach FETCH_HEAD \
    && cmake -S /build/vobsub2srt \
        -B /build/output \
        -DCMAKE_BUILD_TYPE=MinSizeRel \
    && cmake --build /build/output --parallel \
    && cmake --install /build/output


# ============================================================
# Stage 2: Runtime
# ============================================================

FROM ${PYTHON_IMAGE} AS runtime

ARG PUID=1000
ARG PGID=1000

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    HOME=/tmp

# ------------------------------------------------------------
# System dependencies
# ------------------------------------------------------------

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ffmpeg \
        libgl1 \
        libglib2.0-0 \
        mkvtoolnix \
        tzdata \
        tesseract-ocr \
        tesseract-ocr-ara \
        tesseract-ocr-ces \
        tesseract-ocr-chi-sim \
        tesseract-ocr-chi-tra \
        tesseract-ocr-dan \
        tesseract-ocr-deu \
        tesseract-ocr-ell \
        tesseract-ocr-eng \
        tesseract-ocr-fin \
        tesseract-ocr-fra \
        tesseract-ocr-heb \
        tesseract-ocr-hin \
        tesseract-ocr-hun \
        tesseract-ocr-ind \
        tesseract-ocr-ita \
        tesseract-ocr-jpn \
        tesseract-ocr-kor \
        tesseract-ocr-msa \
        tesseract-ocr-nld \
        tesseract-ocr-nor \
        tesseract-ocr-pol \
        tesseract-ocr-por \
        tesseract-ocr-ron \
        tesseract-ocr-rus \
        tesseract-ocr-spa \
        tesseract-ocr-swe \
        tesseract-ocr-tha \
        tesseract-ocr-tur \
        tesseract-ocr-ukr \
        tesseract-ocr-vie \
    && rm -rf /var/lib/apt/lists/*

# ------------------------------------------------------------
# VobSub2SRT binary
# ------------------------------------------------------------

COPY --from=vobsub2srt-build \
    /usr/local/bin/vobsub2srt \
    /usr/local/bin/vobsub2srt

# Verify shared library dependencies
RUN if ldd /usr/local/bin/vobsub2srt | grep -q "not found"; then \
        echo "ERROR: Missing VobSub2SRT shared libraries"; \
        ldd /usr/local/bin/vobsub2srt; \
        exit 1; \
    fi

# ------------------------------------------------------------
# Python application
# ------------------------------------------------------------

WORKDIR /app

COPY requirements.txt ./

RUN --mount=type=cache,target=/root/.cache/pip \
    pip install --no-warn-script-location -r requirements.txt

COPY src/ ./src/
COPY subextractor.py scheduler.py ./

# ------------------------------------------------------------
# Non-root user
# ------------------------------------------------------------

RUN groupadd --gid ${PGID} appgroup \
    && useradd \
        --uid ${PUID} \
        --gid ${PGID} \
        --no-create-home \
        --home-dir /tmp \
        --shell /usr/sbin/nologin \
        appuser \
    && chown -R ${PUID}:${PGID} /app

USER ${PUID}:${PGID}

ENTRYPOINT ["python", "/app/subextractor.py"]

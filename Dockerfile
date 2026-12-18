FROM python:3.12-slim AS vobsub2srt-build

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        build-essential cmake git libtesseract-dev libtiff-dev pkg-config \
    && rm -rf /var/lib/apt/lists/*

RUN git init /build/vobsub2srt \
    && git -C /build/vobsub2srt fetch --depth 1 \
        https://github.com/ferreira-igor/VobSub2SRT.git 3c125d768d8ae485a0837b7656a89ded7e712615 \
    && git -C /build/vobsub2srt checkout --detach FETCH_HEAD \
    && cmake -S /build/vobsub2srt -B /build/output -DCMAKE_BUILD_TYPE=MinSizeRel \
    && cmake --build /build/output \
    && cmake --install /build/output

FROM python:3.12-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ffmpeg libgl1 libglib2.0-0 mkvtoolnix tzdata tesseract-ocr \
        tesseract-ocr-ara tesseract-ocr-ces tesseract-ocr-chi-sim \
        tesseract-ocr-chi-tra tesseract-ocr-dan tesseract-ocr-deu \
        tesseract-ocr-ell tesseract-ocr-eng tesseract-ocr-fin \
        tesseract-ocr-fra tesseract-ocr-heb tesseract-ocr-hin \
        tesseract-ocr-hun tesseract-ocr-ind tesseract-ocr-ita \
        tesseract-ocr-jpn tesseract-ocr-kor tesseract-ocr-msa \
        tesseract-ocr-nld tesseract-ocr-nor tesseract-ocr-pol \
        tesseract-ocr-por tesseract-ocr-ron tesseract-ocr-rus \
        tesseract-ocr-spa tesseract-ocr-swe tesseract-ocr-tha \
        tesseract-ocr-tur tesseract-ocr-ukr tesseract-ocr-vie \
    && rm -rf /var/lib/apt/lists/*

COPY --from=vobsub2srt-build /usr/local/bin/vobsub2srt /usr/local/bin/
COPY --from=vobsub2srt-build /usr/local/share/doc/vobsub2srt/ /usr/local/share/doc/vobsub2srt/

WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY src/ ./src/
COPY subextractor.py ./
COPY scheduler.py ./

RUN useradd --create-home --uid 10001 appuser \
    && chown -R appuser:appuser /app

USER appuser
ENTRYPOINT ["python", "/app/subextractor.py"]

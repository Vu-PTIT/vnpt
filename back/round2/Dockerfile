FROM --platform=linux/amd64 python:3.12-slim-bookworm

# Open-source CPU-only OCR (Tesseract 5 vie+eng, Apache-2.0) and PDF rendering (Poppler, GPL-2.0)
# explicitly permitted by Track 2 FAQ Q23-Q24 for text recognition inside the harness container.
RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr \
    tesseract-ocr-vie \
    tesseract-ocr-eng \
    poppler-utils \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

WORKDIR /harness
COPY vnpt_team /harness/vnpt_team
RUN chmod -R a+rX /harness/vnpt_team

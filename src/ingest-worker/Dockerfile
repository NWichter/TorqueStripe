FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir torch==2.9.1 torchvision==0.24.1 --index-url https://download.pytorch.org/whl/cpu
RUN pip install --no-cache-dir docling==2.156.0 docling-core==2.109.0 docling-ibm-models==4.0.5 rapidocr==3.10.0 onnxruntime pymupdf pillow
ENV OMP_NUM_THREADS=2 DOCLING_ARTIFACTS_PATH=/models
RUN docling-tools models download -o /models layout tableformer \
    && python -c "from rapidocr import RapidOCR; RapidOCR()"
WORKDIR /app
COPY worker.py ./
ENTRYPOINT ["python", "worker.py"]
CMD ["--docs", "/data/docs/SFS_HackApertus_Basel_2026", "--cache", "/data/index/docling_cache"]

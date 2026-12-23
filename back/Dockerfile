FROM python:3.12-slim AS model
# Same bundle (and checksum) that Chroma uses for its default embedding model.
ADD --checksum=sha256:913d7300ceae3b2dbc2c50d1de4baacab4be7b9380491c27fab7418616a16ec3 \
    https://chroma-onnx-models.s3.amazonaws.com/all-MiniLM-L6-v2/onnx.tar.gz /tmp/model.tar.gz
RUN mkdir -p /models/all-MiniLM-L6-v2 \
    && tar xzf /tmp/model.tar.gz -C /models/all-MiniLM-L6-v2 --strip-components=1 --no-same-owner

FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY --from=model /models /models
COPY data ./data
COPY app ./app
USER nobody
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

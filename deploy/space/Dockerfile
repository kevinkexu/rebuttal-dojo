FROM python:3.11-slim
RUN useradd -m -u 1000 user
ENV HF_HOME=/home/user/hf PYTHONUNBUFFERED=1
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu \
 && pip install --no-cache-dir numpy scikit-learn bm25s sentence-transformers huggingface_hub
USER user
WORKDIR /home/user/app
RUN python -c "from huggingface_hub import snapshot_download as d; d('BAAI/bge-m3', ignore_patterns=['onnx/*', 'imgs/*', '*.onnx*'])"
COPY --chown=user:user . .
EXPOSE 7860
CMD ["bash", "start.sh"]

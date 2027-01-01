FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 MPLBACKEND=Agg \
    OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 MKL_NUM_THREADS=2
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
ARG WITH_TORCH=0
RUN if [ "$WITH_TORCH" = "1" ]; then pip install --no-cache-dir torch==2.8.0 --index-url https://download.pytorch.org/whl/cpu; fi
ARG WITH_SHAP=0
RUN if [ "$WITH_SHAP" = "1" ]; then pip install --no-cache-dir shap==0.48.0; fi
ARG WITH_TF=0
RUN if [ "$WITH_TF" = "1" ]; then pip install --no-cache-dir tensorflow-cpu==2.19.1; fi
COPY aegis ./aegis
COPY tests ./tests
COPY docs ./docs
CMD ["python", "-m", "aegis", "--help"]

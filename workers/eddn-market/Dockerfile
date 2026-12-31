FROM python:3.12-slim
WORKDIR /app
RUN pip install --no-cache-dir --only-binary=:all: pyzmq==27.3.0
COPY listener.py .
USER 65534:65534
EXPOSE 8080
CMD ["python", "-u", "-B", "listener.py"]

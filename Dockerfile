FROM python:3.12-slim

WORKDIR /app
COPY . .
EXPOSE 8080
VOLUME ["/app/data"]
CMD ["python", "run.py"]

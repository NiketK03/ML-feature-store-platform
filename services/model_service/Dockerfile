FROM python:3.11-slim

WORKDIR /app
COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

RUN mkdir -p /app/services \
    && touch /app/services/__init.py__

COPY . /app/services/model_service
ENV PYTHONUNBUFFERED=1

CMD ["uvicorn", "services.model_service.main:app", "--host", "0.0.0.0", "--port", "8001"]

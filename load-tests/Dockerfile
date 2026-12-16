FROM python:3.12-slim

RUN pip install --no-cache-dir locust==2.48.0

WORKDIR /load
COPY locustfile.py .

ENV LOAD_STAGES="60:5,60:20,120:40"

# Results are written as CSV and HTML to /results
ENTRYPOINT ["locust", "-f", "locustfile.py", "--headless", "--only-summary"]

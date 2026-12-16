FROM python:3.12-slim

# Chromium browser and its matching driver for headless Selenium tests
RUN apt-get update \
    && apt-get install -y --no-install-recommends chromium chromium-driver \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /tests

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY conftest.py test_ui.py ./

ENV CHROME_BIN=/usr/bin/chromium \
    CHROMEDRIVER_PATH=/usr/bin/chromedriver \
    REPORT_DIR=/reports \
    HOME=/tmp

RUN mkdir -p /reports && chmod 777 /reports

# JUnit XML for Jenkins, a self-contained HTML report, and screenshots of failures
CMD ["pytest", "-v", "-p", "no:cacheprovider", \
     "--junitxml=/reports/functional-report.xml", \
     "--html=/reports/functional-report.html", "--self-contained-html"]

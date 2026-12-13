FROM apache/airflow:3.4.1-python3.12

USER root
RUN apt-get update && apt-get install -y --no-install-recommends openjdk-17-jre-headless \
    && rm -rf /var/lib/apt/lists/*

# The pipeline gets its own environment, so its packages cannot clash with Airflow's.
COPY requirements.txt /tmp/requirements.txt
RUN python -m venv /opt/airflow/venv \
    && /opt/airflow/venv/bin/pip install --no-cache-dir -r /tmp/requirements.txt \
    && PLAYWRIGHT_BROWSERS_PATH=/opt/airflow/browsers /opt/airflow/venv/bin/playwright install --with-deps chromium \
    && chmod -R a+rX /opt/airflow/browsers
ENV PLAYWRIGHT_BROWSERS_PATH=/opt/airflow/browsers
USER airflow

FROM python:3.11-slim
WORKDIR /srv/rain-ledger
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY rainledger/ rainledger/
COPY tests/ tests/
COPY sample_data/ sample_data/
ENTRYPOINT ["python3", "-m", "rainledger"]

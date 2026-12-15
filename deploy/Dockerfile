FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
WORKDIR /app
ENV PYTHONPATH=/app/src PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 AKG_CONTAINER=1
COPY src/akg/*.py src/akg/
COPY src/akg/assets/s07.json src/akg/assets/
COPY verification/tool-candidate.json verification/synthetic.py verification/reference.json verification/input.json verification/changed.json verification/
COPY workbench/*.py workbench/
COPY workbench/java/Host.java workbench/java/
COPY workbench/config/acline-dev-measure-synthetic-v1.json workbench/config/gateways.json workbench/config/workbench-llm-profiles.json workbench/config/
COPY workbench/static/*.html workbench/static/*.svg workbench/static/*.css workbench/static/*.js workbench/static/
ARG RELEASE
ENV AKG_RELEASE=$RELEASE
USER 10001:10001
EXPOSE 18789
ENTRYPOINT ["python", "-m", "workbench.server"]

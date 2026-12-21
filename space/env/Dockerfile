# OpenEnv Space for the checker environment (T413). Built and pushed only by the owner (H9).
FROM python:3.12-slim
WORKDIR /app
COPY . /src
RUN pip install --no-cache-dir "/src[env]" && rm -rf /src
ENV ADDSUP_SNAPSHOT=demo
EXPOSE 8000
CMD ["uvicorn", "addsup.env.openenv_app:app", "--host", "0.0.0.0", "--port", "8000"]

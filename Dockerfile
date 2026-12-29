FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOST=0.0.0.0 PORT=8080
RUN groupadd --system lab && useradd --system --gid lab --no-create-home lab
COPY --chown=lab:lab app/ ./app/
USER lab
EXPOSE 8080
ENTRYPOINT ["python", "-m", "app.service"]
CMD ["gateway"]

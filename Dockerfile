# Job Application Helper — API container.
# Build:  docker build -t job-application-helper .
# Run:    docker run -p 8000:8000 job-application-helper
# With a real key: docker run -p 8000:8000 -e LLM_API_KEY=... job-application-helper
FROM python:3.12-slim

WORKDIR /app

# Install dependencies first (cached unless requirements change).
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Then copy the code.
COPY . .

EXPOSE 8000

# The API runs in mock mode unless LLM_API_KEY is passed with -e.
# ${PORT:-8000}: hosts like Render assign the port at runtime.
# The SQLite file lives at /app/data/app.db inside the container. On
# Render's free tier there is no persistent disk, so data resets on
# redeploy — see README.md.
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]

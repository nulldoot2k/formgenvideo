FROM python:3.10-slim

# ========= System Tools ==========
RUN apt-get update && apt-get install -y \
    ffmpeg \
    git \
    build-essential \
    libsndfile1 \
    && rm -rf /var/lib/apt/lists/*

# ========= Workdir ==========
WORKDIR /app

# ========= Install Python Dependencies ==========
COPY requirements.txt .
RUN pip install --upgrade pip && pip install --no-cache-dir -r requirements.txt

# Add RQ binary path
ENV PATH="/usr/local/bin:${PATH}"

COPY . .

ENV PYTHONUNBUFFERED=1

CMD ["python", "app.py"]

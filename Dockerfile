FROM python:3.10-slim

RUN apt-get update && apt-get install -y \
    ffmpeg \
    libsm6 \
    libxext6 \
    libxrender-dev \
    libgomp1 \
    fonts-dejavu-core \
    fontconfig \
    && rm -rf /var/lib/apt/lists/*

# KHÔNG CÀI IMAGEMAGICK - DÙNG PIL THAY THẾ

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN mkdir -p /app/data/uploads /app/data/outputs

# Set environment variables
ENV FFMPEG_BINARY=/usr/bin/ffmpeg
ENV IMAGEMAGICK_BINARY=""

EXPOSE 5000

CMD ["python", "app.py"]

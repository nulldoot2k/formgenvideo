import os
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from moviepy.editor import (
    VideoFileClip,
    ImageClip,
    AudioFileClip,
    concatenate_videoclips,
    CompositeVideoClip,
)
from gtts import gTTS
import time


class VideoProcessor:
    def __init__(
        self,
        orientation,
        title,
        content,
        media_files,
        voice_gender,
        font_style,
        transition_effect,
        enable_subtitle,
        voice_speed,
        output_folder,
        progress_callback=None,
    ):

        self.orientation = orientation
        self.title = title
        self.content = content
        self.media_files = media_files or []
        self.voice_gender = voice_gender
        self.font_style = font_style
        self.transition_effect = transition_effect
        self.enable_subtitle = enable_subtitle
        self.voice_speed = voice_speed
        self.output_folder = output_folder
        self.progress = progress_callback or (lambda *a, **k: None)

        if orientation == "vertical":
            self.width, self.height = 1080, 1920
        else:
            self.width, self.height = 1920, 1080

        self.audio_path = os.path.join(self.output_folder, "audio.mp3")

    # ======================================================
    # TẠO VOICE
    # ======================================================
    def create_voice(self):
        self.progress(5, 5, "Đang tạo giọng đọc...")

        tts = gTTS(self.content, lang="vi", slow=False)
        tts.save(self.audio_path)

        # speed tuning
        if self.voice_speed != 1.0:
            import subprocess

            sped = os.path.join(self.output_folder, "audio_sped.mp3")

            subprocess.call(
                [
                    "ffmpeg",
                    "-y",
                    "-i",
                    self.audio_path,
                    "-filter:a",
                    f"atempo={self.voice_speed}",
                    sped,
                ]
            )

            self.audio_path = sped

    # ======================================================
    # CẮT SUBTITLE
    # ======================================================
    def split_subtitle(self):
        """Tạo subtitle chia đều theo thời gian dựa vào tổng độ dài audio."""

        self.progress(10, 12, "Đang chia phụ đề...")

        audio = AudioFileClip(self.audio_path)
        duration = audio.duration

        words = self.content.split()
        total_words = len(words)

        # chia phụ đề theo mỗi 2 – 3 giây
        seg_len = max(8, total_words // max(1, int(duration / 2.5)))
        segments = []

        idx = 0
        t = 0
        while idx < total_words:
            chunk = words[idx : idx + seg_len]
            text = " ".join(chunk)
            d = len(chunk) / total_words * duration

            segments.append(
                {"text": text, "start": t, "duration": d}
            )

            t += d
            idx += seg_len

        return segments

    # ======================================================
    # TẠO ẢNH SUBTITLE
    # ======================================================
    def create_subtitle_image(self, text, index):
        txt = text.strip()

        img = Image.new("RGBA", (self.width, 200), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)

        fontsize = 48
        font = ImageFont.truetype("Arial.ttf", fontsize)

        # tính toán text wrap vừa khung
        W = self.width - 200
        lines = []
        words = txt.split()
        line = ""
        for w in words:
            if draw.textlength(line + w + " ", font=font) < W:
                line += w + " "
            else:
                lines.append(line)
                line = w + " "
        lines.append(line)

        h = 50 * len(lines)
        y = (200 - h) // 2

        for l in lines:
            draw.text((100, y), l, font=font, fill="white")
            y += 50

        # Lưu ra file để MoviePy load nhanh hơn
        path = os.path.join(self.output_folder, f"sub_{index}.png")
        img.save(path, quality=95)

        return path

    # ======================================================
    # TẠO CLIP ẢNH / VIDEO
    # ======================================================
    def create_media_clip(self, path, duration):
        ext = path.lower().split(".")[-1]

        if ext in ["mp4", "mov", "avi"]:
            clip = VideoFileClip(path).resize((self.width, self.height))
            return clip.set_duration(duration)

        # ảnh
        img = Image.open(path).convert("RGB")
        img = img.resize((self.width, self.height), Image.LANCZOS)
        tmp = os.path.join(self.output_folder, f"img_{abs(hash(path))}.jpg")
        img.save(tmp, quality=85)

        return ImageClip(tmp).set_duration(duration)

    # ======================================================
    # RENDER VIDEO
    # ======================================================
    def create_video(self):
        self.progress(15, 15, "Đang chuẩn bị media...")

        self.create_voice()

        segments = self.split_subtitle()

        # MEDIA
        media_clips = []
        equal_dur = sum(seg["duration"] for seg in segments) / max(1, len(self.media_files) or 1)

        if self.media_files:
            for m in self.media_files:
                media_clips.append(self.create_media_clip(m, equal_dur))
        else:
            # nếu không có media → nền đen
            img = Image.new("RGB", (self.width, self.height), (20, 20, 20))
            tmp = os.path.join(self.output_folder, "blank.jpg")
            img.save(tmp)
            media_clips = [ImageClip(tmp).set_duration(equal_dur)]

        self.progress(30, 30, "Đang ghép media...")

        base = concatenate_videoclips(media_clips, method="compose")

        # SUBTITLE
        self.progress(50, 50, "Đang tạo phụ đề...")

        subclips = []
        if self.enable_subtitle:
            for i, seg in enumerate(segments):
                img_path = self.create_subtitle_image(seg["text"], i)
                sc = (
                    ImageClip(img_path)
                    .set_start(seg["start"])
                    .set_duration(seg["duration"])
                    .set_position(("center", int(self.height * 0.8)))
                )
                subclips.append(sc)

        final = CompositeVideoClip([base] + subclips)

        audio = AudioFileClip(self.audio_path)
        final = final.set_audio(audio)

        out = os.path.join(self.output_folder, "video_result.mp4")

        self.progress(70, 70, "Đang render video...")

        final.write_videofile(
            out,
            fps=24,
            codec="libx264",
            audio_codec="aac",
            preset="veryfast",
            threads=4,
            logger=None,
        )

        self.progress(100, 100, "Hoàn tất")

        return out

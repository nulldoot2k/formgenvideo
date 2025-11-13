import os
import time
import numpy as np
from gtts import gTTS
from pydub import AudioSegment, silence
from moviepy.editor import (
    AudioFileClip, VideoFileClip, ImageClip, CompositeVideoClip, concatenate_videoclips
)
from PIL import Image, ImageDraw, ImageFont
import textwrap


class VideoProcessor:
    def __init__(self, orientation, title, content, media_files,
                 voice_gender, font_style, transition_effect,
                 enable_subtitle, output_folder, voice_speed=1.0,
                 progress_callback=None):

        self.orientation = orientation
        self.title = title
        self.content = content
        self.media_files = media_files
        self.voice_gender = voice_gender
        self.font_style = font_style
        self.transition_effect = transition_effect
        self.enable_subtitle = enable_subtitle
        self.output_folder = output_folder
        self.voice_speed = voice_speed
        self.progress = progress_callback

        if orientation == "vertical":
            self.width, self.height = 1080, 1920
        else:
            self.width, self.height = 1920, 1080

        self.font_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


    def update(self, step, percent, msg):
        if self.progress:
            self.progress(step, percent, msg)


    def generate_audio(self):
        self.update(1, 10, "Tạo audio từ văn bản...")
        tts = gTTS(self.title + ". " + self.content, lang="vi")
        out = os.path.join(self.output_folder, f"audio_{int(time.time())}.mp3")
        tts.save(out)
        return out


    def detect_silence_segments(self, audio_path):
        self.update(2, 20, "Phân đoạn phụ đề...")

        audio = AudioSegment.from_file(audio_path, format="mp3")
        silences = silence.detect_silence(
            audio,
            min_silence_len=700,
            silence_thresh=audio.dBFS - 16
        )

        words = self.content.split()
        if not silences:
            dur = AudioFileClip(audio_path).duration
            return [{"text": self.content, "start": 3, "duration": dur - 3}]

        segments = []
        prev = 0
        for start, end in silences:
            seg_text = " ".join(words[:10])  # mỗi đoạn 10 từ
            words = words[10:]

            segments.append({
                "text": seg_text,
                "start": 3 + prev / 1000,
                "duration": (start - prev) / 1000
            })
            prev = end

        return segments


    def create_subtitle_image(self, text):
        img = Image.new("RGBA", (self.width, 300), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)

        font = ImageFont.truetype(self.font_path, 50)
        wrapped = textwrap.fill(text, width=45)

        bbox = draw.textbbox((0, 0), wrapped, font=font)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]

        x = (self.width - tw) // 2
        y = (300 - th) // 2

        draw.text((x, y), wrapped, fill="white", font=font)

        path = os.path.join(self.output_folder, f"sub_{abs(hash(text))}.png")
        img.save(path)
        return path


    def process_media(self, path, duration):
        if path.lower().endswith(("png", "jpg", "jpeg")):
            img = Image.open(path).resize((self.width, self.height))
            return ImageClip(np.array(img)).set_duration(duration)
        else:
            v = VideoFileClip(path)
            return v.resize((self.width, self.height)).set_duration(duration)


    def create_video(self):
        audio_path = self.generate_audio()
        audio_clip = AudioFileClip(audio_path)

        title_clip = ImageClip(np.zeros((self.height, self.width, 3), dtype=np.uint8) + 40)\
            .set_duration(3)

        clips = [title_clip]

        if self.media_files:
            per = max(audio_clip.duration - 3, 3) / len(self.media_files)
            for m in self.media_files:
                clips.append(self.process_media(m, per))

        base = concatenate_videoclips(clips, method="compose")
        final = base.set_audio(audio_clip)

        if self.enable_subtitle:
            segments = self.detect_silence_segments(audio_path)
            subs = []
            for seg in segments:
                img = self.create_subtitle_image(seg["text"])
                sc = ImageClip(img).set_start(seg["start"])\
                                   .set_duration(seg["duration"])\
                                   .set_position(("center", int(self.height * 0.8)))
                subs.append(sc)
            final = CompositeVideoClip([final] + subs)

        out = os.path.join(self.output_folder, f"video_{int(time.time())}.mp4")
        final.write_videofile(
            out,
            fps=24,
            codec="libx264",
            audio_codec="aac",
            preset="veryfast",   # tăng tốc 2–3 lần
            threads=4,           # tận dụng nhiều CPU
            logger=None          # giảm log để nhanh hơn
        )

        return out

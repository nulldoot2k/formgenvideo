import os
import subprocess
from gtts import gTTS


def run_cmd(cmd):
    """Chạy lệnh shell, raise nếu lỗi."""
    subprocess.run(cmd, check=True)


def ffprobe_duration(path):
    """Lấy duration audio/video bằng ffprobe (giây)."""
    import json
    result = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "json",
            path,
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    data = json.loads(result.stdout)
    return float(data["format"]["duration"])


class VideoPipeline:
    """
    Pipeline:
    - Tạo voice (gTTS) -> tts.mp3
    - Lấy duration audio
    - Sinh subtitle.srt chia đều text theo thời gian
    - Chuẩn hóa media -> các clip mp4 cùng resolution
    - FFmpeg concat -> base.mp4
    - FFmpeg ghép audio + burn srt -> final.mp4
    """

    def __init__(self, work_dir, progress):
        self.work = work_dir
        self.progress = progress
        os.makedirs(self.work, exist_ok=True)

    # ============================
    # STEP 1 — TTS
    # ============================
    def generate_voice(self, text, speed=1.0):
        self.progress(5, "Đang tạo giọng đọc...")

        mp3 = os.path.join(self.work, "tts.mp3")

        tts = gTTS(text=text, lang="vi")
        tts.save(mp3)

        if speed != 1.0:
            sped = os.path.join(self.work, "tts_sped.mp3")
            run_cmd(
                [
                    "ffmpeg",
                    "-y",
                    "-i",
                    mp3,
                    "-filter:a",
                    f"atempo={speed}",
                    sped,
                ]
            )
            mp3 = sped

        return mp3

    # ============================
    # STEP 2 — Subtitle SRT
    # ============================
    def generate_srt(self, text, duration):
        self.progress(15, "Đang tạo phụ đề...")

        srt = os.path.join(self.work, "subtitle.srt")

        words = text.split()
        total = len(words)
        if total == 0:
            raise ValueError("No text to speak")

        # mỗi đoạn ~2.5s
        approx_seg = int(duration / 2.5) or 1
        chunk_size = max(5, total // approx_seg)

        idx = 1
        t = 0.0
        with open(srt, "w", encoding="utf8") as f:
            i = 0
            while i < total:
                chunk = words[i : i + chunk_size]
                seg_text = " ".join(chunk)
                seg_word = len(chunk)
                seg_duration = duration * seg_word / total

                def fmt(sec):
                    h = int(sec // 3600)
                    m = int((sec % 3600) // 60)
                    s = sec % 60
                    return f"{h:02d}:{m:02d}:{s:06.3f}".replace(".", ",")

                start = fmt(t)
                end = fmt(t + seg_duration)

                f.write(f"{idx}\n")
                f.write(f"{start} --> {end}\n")
                f.write(seg_text + "\n\n")

                idx += 1
                t += seg_duration
                i += chunk_size

        return srt

    # ============================
    # STEP 3 — Chuẩn hóa media
    # ============================
    def prepare_media_clips(self, media_files, resolution, duration):
        """
        Chuẩn hóa mỗi media thành 1 mp4 with duration = duration / len(media_files)
        Nếu không có media: tạo nền màu tím.
        """
        self.progress(30, "Đang chuẩn hóa media...")

        clips = []
        if not media_files:
            # tạo nền trống
            color = os.path.join(self.work, "blank.mp4")
            run_cmd(
                [
                    "ffmpeg",
                    "-y",
                    "-f",
                    "lavfi",
                    "-i",
                    f"color=c=0x181733:s={resolution}:d={duration}",
                    color,
                ]
            )
            clips.append(color)
            return clips

        per = duration / len(media_files)

        for idx, src in enumerate(media_files):
            ext = src.lower().split(".")[-1]
            out = os.path.join(self.work, f"media_{idx}.mp4")

            if ext in ["jpg", "jpeg", "png"]:
                # ảnh -> video
                run_cmd(
                    [
                        "ffmpeg",
                        "-y",
                        "-loop",
                        "1",
                        "-i",
                        src,
                        "-t",
                        str(per),
                        "-vf",
                        f"scale={resolution}:force_original_aspect_ratio=cover",
                        "-preset",
                        "ultrafast",
                        out,
                    ]
                )
            else:
                # video -> resize + cắt
                run_cmd(
                    [
                        "ffmpeg",
                        "-y",
                        "-i",
                        src,
                        "-t",
                        str(per),
                        "-vf",
                        f"scale={resolution}:force_original_aspect_ratio=cover",
                        "-preset",
                        "ultrafast",
                        out,
                    ]
                )

            clips.append(out)

        return clips

    # ============================
    # STEP 4 — FFmpeg concat
    # ============================
    def concat_clips(self, clips):
        self.progress(50, "Đang ghép đoạn video...")

        listfile = os.path.join(self.work, "concat.txt")
        with open(listfile, "w") as f:
            for c in clips:
                f.write(f"file '{c}'\n")

        base = os.path.join(self.work, "base.mp4")
        run_cmd(
            [
                "ffmpeg",
                "-y",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                listfile,
                "-c",
                "copy",
                base,
            ]
        )

        return base

    # ============================
    # STEP 5 — Burn SRT + gắn audio
    # ============================
    def mux_audio_sub(self, base, audio, srt):
        self.progress(75, "Đang gắn audio & phụ đề...")

        final_path = os.path.join(self.work, "final.mp4")
        run_cmd(
            [
                "ffmpeg",
                "-y",
                "-i",
                base,
                "-i",
                audio,
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-vf",
                f"subtitles={srt}",
                "-c:a",
                "aac",
                "-shortest",
                final_path,
            ]
        )

        self.progress(100, "Hoàn tất video!")
        return final_path

    # ============================
    # RUN ALL
    # ============================
    def run(self, text, media_files, resolution="1920:1080"):
        audio = self.generate_voice(text)
        duration = ffprobe_duration(audio)
        srt = self.generate_srt(text, duration)
        clips = self.prepare_media_clips(media_files, resolution, duration)
        base = self.concat_clips(clips)
        final_video = self.mux_audio_sub(base, audio, srt)
        # trả về đường dẫn tương đối (để gửi ra API)
        rel = os.path.relpath(final_video, start="data/jobs")
        return os.path.join("data/jobs", rel)

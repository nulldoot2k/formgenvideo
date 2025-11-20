import os
from pathlib import Path
import subprocess
from gtts import gTTS
from PIL import Image, ImageDraw, ImageFont
import numpy as np
import re
import warnings
import random
import json
warnings.filterwarnings('ignore')

class VideoPipeline:
    def __init__(self, job_id, job_data):
        self.job_id = job_id
        self.data = job_data
        self.output_dir = Path(f"data/outputs/{job_id}")
        self.output_dir.mkdir(parents=True, exist_ok=True)
        
        if self.data['orientation'] == 'horizontal':
            self.width, self.height = 1280, 720
        else:
            self.width, self.height = 720, 1280
        
        # Font mapping
        self.font_map = {
            'arial': '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',
            'impact': '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',
            'times': '/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf',
            'courier': '/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf',
            'comic': '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',
            'georgia': '/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf',
        }
        
        # Subtitle color mapping
        self.subtitle_colors = {
            'white': '&H00FFFFFF',
            'yellow': '&H0000FFFF',
            'cyan': '&H00FFFF00',
            'green': '&H0000FF00'
        }
    
    def create_video(self):
        """Tạo video với các tính năng nâng cao"""
        try:
            print(f"[Pipeline] === BẮT ĐẦU TẠO VIDEO V2.1 (FIXED) ===")
            
            # 1. Tạo audio GỐC trước (chưa speed, chưa effect)
            print(f"[Pipeline] 1. Tạo audio gốc...")
            original_audio = self.create_original_audio()
            original_duration = self.get_audio_duration(original_audio)
            print(f"[Pipeline] ✓ Audio gốc: {original_audio} (duration: {original_duration:.2f}s)")
            
            # 2. Apply voice speed và effects
            print(f"[Pipeline] 2. Apply voice speed và effects...")
            final_audio = self.apply_voice_speed_and_effects(original_audio)
            final_duration = self.get_audio_duration(final_audio)
            speed = self.data.get('voice_speed', 1.0)
            print(f"[Pipeline] ✓ Audio final: {final_audio} (duration: {final_duration:.2f}s, speed: {speed}x)")
            
            # 3. Kiểm tra có media files không
            has_media = len(self.data.get('media_files', [])) > 0
            
            if has_media:
                print(f"[Pipeline] 3. Xử lý {len(self.data['media_files'])} media files...")
                bg_video_path = self.create_media_slideshow(final_duration)
                print(f"[Pipeline] ✓ Media slideshow: {bg_video_path}")
            else:
                print(f"[Pipeline] 3. Tạo background mặc định...")
                bg_path = self.create_background()
                bg_video_path = self.convert_image_to_video(bg_path, final_duration)
                print(f"[Pipeline] ✓ Background video: {bg_video_path}")
            
            # 4. Tạo subtitle - TRUYỀN CẢ ORIGINAL VÀ FINAL DURATION
            subtitle_path = None
            if self.data['enable_subtitle']:
                print(f"[Pipeline] 4. Tạo subtitle TikTok style...")
                subtitle_path = self.create_tiktok_style_subtitle(original_duration, final_duration)
                print(f"[Pipeline] ✓ Subtitle: {subtitle_path}")
            
            # 5. Tạo title overlay
            print(f"[Pipeline] 5. Tạo title overlay...")
            title_path = self.create_title_image()
            print(f"[Pipeline] ✓ Title: {title_path}")
            
            # 6. Render video với ffmpeg
            print(f"[Pipeline] 6. Render video với ffmpeg...")
            output_path = self.render_final_video_with_media(bg_video_path, title_path, final_audio, subtitle_path, final_duration)
            
            print(f"[Pipeline] ✓✓✓ VIDEO HOÀN THÀNH: {output_path}")
            return output_path
            
        except Exception as e:
            print(f"[Pipeline] ✗✗✗ LỖI: {e}")
            import traceback
            traceback.print_exc()
            raise
    
    def create_original_audio(self):
        """Tạo audio gốc (chưa speed, chưa effect)"""
        audio_path = self.output_dir / "voice_original.mp3"
        tts = gTTS(text=self.data['content'], lang='vi', slow=False, lang_check=False)
        tts.save(str(audio_path))
        return audio_path
    
    def apply_voice_speed_and_effects(self, original_audio):
        """Apply voice speed và effects lên audio gốc"""
        audio_path = original_audio
        
        # 1. Apply speed
        speed = self.data.get('voice_speed', 1.0)
        if speed != 1.0:
            speed_audio = self.output_dir / "voice_speed.mp3"
            
            if 0.5 <= speed <= 2.0:
                filter_str = f'atempo={speed}'
            elif speed < 0.5:
                filter_str = 'atempo=0.5,atempo=' + str(speed/0.5)
            else:
                filter_str = 'atempo=2.0,atempo=' + str(speed/2.0)
            
            cmd = [
                'ffmpeg', '-i', str(audio_path),
                '-filter:a', filter_str,
                '-y', str(speed_audio),
                '-loglevel', 'error'
            ]
            subprocess.run(cmd, check=True)
            audio_path = speed_audio
            print(f"[Pipeline]   ✓ Applied speed {speed}x")
        
        # 2. Apply voice type effect
        audio_path = self.apply_voice_type_effect(audio_path)
        
        # 3. Normalize
        normalized_audio = self.output_dir / "voice_final.mp3"
        cmd = [
            'ffmpeg', '-i', str(audio_path),
            '-filter:a', 'loudnorm=I=-16:TP=-1.5:LRA=11',
            '-y', str(normalized_audio),
            '-loglevel', 'error'
        ]
        try:
            subprocess.run(cmd, check=True)
            print(f"[Pipeline]   ✓ Normalized audio")
            return normalized_audio
        except:
            return audio_path
    
    def apply_voice_type_effect(self, audio_path):
        """Áp dụng hiệu ứng dựa trên voice type"""
        voice_type = self.data.get('voice_type', 'standard')
        
        if voice_type == 'standard':
            return audio_path
        
        output_path = self.output_dir / f"voice_{voice_type}.mp3"
        
        if voice_type == 'young':
            filter_str = 'asetrate=48000*1.12,aresample=48000,bass=g=2'
        elif voice_type == 'mature':
            filter_str = 'asetrate=48000*0.92,aresample=48000,bass=g=3'
        elif voice_type == 'robot':
            filter_str = 'vibrato=f=5:d=0.5,chorus=0.5:0.9:50:0.4:0.25:2'
        else:
            return audio_path
        
        try:
            cmd = [
                'ffmpeg', '-i', str(audio_path),
                '-filter:a', filter_str,
                '-y', str(output_path),
                '-loglevel', 'error'
            ]
            subprocess.run(cmd, check=True)
            print(f"[Pipeline]   ✓ Applied voice type: {voice_type}")
            return output_path
        except:
            print(f"[Pipeline] ⚠ Không thể áp dụng voice effect, dùng bản gốc")
            return audio_path
    
    def get_audio_duration(self, audio_path):
        """Lấy độ dài audio"""
        cmd = [
            'ffprobe', '-v', 'error',
            '-show_entries', 'format=duration',
            '-of', 'default=noprint_wrappers=1:nokey=1',
            str(audio_path)
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        return float(result.stdout.strip())
    
    def create_tiktok_style_subtitle(self, original_duration, final_duration):
        subtitle_path = self.output_dir / "subtitles.ass"
        text = self.data['content'].strip()

        # Tách từ CHÍNH XÁC - chỉ lấy từ thực sự, không lấy dấu câu riêng
        words = []
        for word in text.split():
            # Loại bỏ dấu câu ở đầu/cuối nhưng giữ lại info về dấu câu
            clean_word = word.strip('.,!?;:\"\'()[]{}')
            if clean_word:
                has_pause = bool(re.search(r'[.,!?;:]', word))
                words.append({
                    'text': clean_word,
                    'has_pause': has_pause,
                    'is_long': len(clean_word) > 8
                })
        
        if not words:
            return None

        total_words = len(words)
        
        # TÍNH TIMING CHUẨN: Dựa trên ORIGINAL duration, sau đó scale theo speed
        voice_speed = self.data.get('voice_speed', 1.0)
        
        # Duration thực tế cho mỗi từ (trước khi apply speed)
        base_duration_per_word = original_duration / total_words
        
        # Scale theo speed: speed càng cao, thời gian mỗi từ càng ngắn
        adjusted_duration_per_word = base_duration_per_word / voice_speed

        # SIZE CHUẨN 100% - KHÔNG SCALE
        user_size = int(self.data.get('subtitle_size', 52))
        font_size = user_size  # Giữ NGUYÊN kích thước user chọn
        
        print(f"[Subtitle] SIZE: User chọn {user_size}px → Render {font_size}px (KHÔNG SCALE)")
        print(f"[Subtitle] TIMING: Original={original_duration:.2f}s, Final={final_duration:.2f}s, Speed={voice_speed}x")
        print(f"[Subtitle] Base duration/word: {base_duration_per_word:.3f}s → Adjusted: {adjusted_duration_per_word:.3f}s")

        pos = self.data.get('subtitle_position', 'bottom')
        align = 2 if pos == 'bottom' else 8 if pos == 'top' else 5
        
        # Margin cũng không cần scale nữa
        margin_v = 100 if pos == 'top' else 140 if pos == 'bottom' else 50

        color = self.subtitle_colors.get(self.data.get('subtitle_color', 'white'), '&H00FFFFFF')
        highlight = '&H0000FFFF'

        ass = f"""[Script Info]
Title: TikTok Subtitle Perfect Sync v2
ScriptType: v4.00+
PlayResX: {self.width}
PlayResY: {self.height}
Collisions: Normal

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Impact,{font_size},{color},&H000000FF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,4,3,{align},50,50,{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

        current_time = 0.0
        words_per_line = 5
        i = 0

        while i < len(words):
            line = words[i:i + words_per_line]
            word_timings = []

            # Tính duration cho từng từ trong line
            for word_obj in line:
                duration = adjusted_duration_per_word
                
                # Điều chỉnh duration dựa trên đặc điểm của từ
                if word_obj['has_pause']:
                    duration *= 1.5  # Pause nhẹ hơn (1.5x thay vì 1.8x)
                if word_obj['is_long']:
                    duration *= 1.2  # Từ dài đọc lâu hơn một chút
                
                word_timings.append(duration)

            # Tạo subtitle cho từng từ
            line_start = current_time
            for j, word_obj in enumerate(line):
                word_text = word_obj['text']
                start = line_start + sum(word_timings[:j])
                end = start + word_timings[j]
                
                # Đảm bảo không vượt quá final_duration
                if end > final_duration:
                    end = final_duration
                if start >= final_duration:
                    break

                # Tạo text với highlight cho từ hiện tại
                parts = []
                for k, w_obj in enumerate(line):
                    w_text = w_obj['text']
                    if k == j:
                        # Từ đang được đọc - màu vàng, bold
                        parts.append(f"{{\c{highlight}\\b1}}{w_text}{{\c{color}\\b0}}")
                    elif k < j:
                        # Từ đã đọc - màu xám
                        parts.append(f"{{\c&H808080&}}{w_text}")
                    else:
                        # Từ chưa đọc - màu gốc
                        parts.append(w_text)
                
                dialogue = " ".join(parts)
                ass += f"Dialogue: 0,{self.format_ass_time(start)},{self.format_ass_time(end)},Default,,0,0,0,,{dialogue}\n"

            current_time += sum(word_timings)
            i += words_per_line

        with open(subtitle_path, 'w', encoding='utf-8') as f:
            f.write(ass)

        print(f"[Subtitle] ✓ HOÀN THÀNH: {total_words} từ | Size {font_size}px | Sync {voice_speed}x speed")
        print(f"[Subtitle] ✓ Predicted end time: {current_time:.2f}s | Actual video: {final_duration:.2f}s")
        
        return subtitle_path
    
    def split_into_words(self, text):
        """Tách text thành các từ"""
        text = re.sub(r'[^\w\sàáạảãâầấậẩẫăằắặẳẵèéẹẻẽêềếệểễìíịỉĩòóọỏõôồốộổỗơờớợởỡùúụủũưừứựửữỳýỵỷỹđ.,!?]', '', text, flags=re.UNICODE)
        words = text.split()
        return [w.strip() for w in words if w.strip()]
    
    def format_ass_time(self, seconds):
        """Format time cho ASS subtitle"""
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        secs = int(seconds % 60)
        centisecs = int((seconds % 1) * 100)
        return f"{hours}:{minutes:02d}:{secs:02d}.{centisecs:02d}"
    
    def create_background(self):
        """Tạo background image"""
        bg_path = self.output_dir / "bg.png"
        img = Image.new('RGB', (self.width, self.height), color='white')
        
        draw = ImageDraw.Draw(img)
        try:
            font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 32)
        except:
            font = ImageFont.load_default()
        
        text = "Video Generator Pro v2"
        try:
            bbox = draw.textbbox((0, 0), text, font=font)
            tw = bbox[2] - bbox[0]
        except:
            tw = len(text) * 20
        
        x = (self.width - tw) // 2
        y = (self.height // 2) - 20
        draw.text((x, y), text, fill=(220, 220, 220), font=font)
        img.save(bg_path)
        return bg_path
    
    def create_title_image(self):
        """Tạo title image overlay"""
        title_path = self.output_dir / "title.png"
        
        img = Image.new('RGBA', (self.width, self.height), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        
        font_file = self.font_map.get(self.data.get('font_style', 'arial'))
        try:
            font = ImageFont.truetype(font_file, 42)
        except:
            font = ImageFont.load_default()
        
        # Word wrap
        text = self.data['title']
        words = text.split()
        lines = []
        current = []
        
        for word in words:
            test = ' '.join(current + [word])
            try:
                bbox = draw.textbbox((0, 0), test, font=font)
                w = bbox[2] - bbox[0]
            except:
                w = len(test) * 25
            
            if w > self.width - 100:
                if current:
                    lines.append(' '.join(current))
                    current = [word]
            else:
                current.append(word)
        
        if current:
            lines.append(' '.join(current))
        
        # Vẽ text
        y = 50
        for line in lines[:2]:
            try:
                bbox = draw.textbbox((0, 0), line, font=font)
                tw = bbox[2] - bbox[0]
            except:
                tw = len(line) * 25
            
            x = (self.width - tw) // 2
            
            # Stroke
            for ox in range(-3, 4):
                for oy in range(-3, 4):
                    if ox != 0 or oy != 0:
                        draw.text((x + ox, y + oy), line, font=font, fill=(0, 0, 0, 255))
            
            # Text chính
            draw.text((x, y), line, font=font, fill=(255, 255, 255, 255))
            y += 70
        
        img.save(title_path)
        return title_path
    
    def convert_image_to_video(self, image_path, duration):
        """Chuyển ảnh thành video"""
        output_path = self.output_dir / "bg_video.mp4"
        
        cmd = [
            'ffmpeg',
            '-loop', '1',
            '-i', str(image_path),
            '-c:v', 'libx264',
            '-t', str(duration),
            '-pix_fmt', 'yuv420p',
            '-vf', f'scale={self.width}:{self.height}',
            '-y',
            str(output_path),
            '-loglevel', 'error'
        ]
        
        subprocess.run(cmd, check=True)
        return output_path
    
    def create_media_slideshow(self, duration):
        """Tạo slideshow từ media files"""
        media_files = self.data.get('media_files', [])
        if not media_files:
            return None
        
        print(f"[Pipeline] Tạo slideshow từ {len(media_files)} files...")
        
        processed_clips = []
        for idx, media_file in enumerate(media_files):
            try:
                print(f"[Pipeline]   Processing {idx+1}/{len(media_files)}: {Path(media_file).name}")
                clip_path = self.process_media_file(media_file, idx)
                if clip_path:
                    processed_clips.append(clip_path)
            except Exception as e:
                print(f"[Pipeline] ⚠ Lỗi xử lý file {media_file}: {e}")
                continue
        
        if not processed_clips:
            print(f"[Pipeline] ⚠ Không có clip nào hợp lệ")
            bg_path = self.create_background()
            return self.convert_image_to_video(bg_path, duration)
        
        print(f"[Pipeline] Đã xử lý {len(processed_clips)}/{len(media_files)} files")
        
        output_path = self.output_dir / "slideshow.mp4"
        
        if len(processed_clips) == 1:
            cmd = [
                'ffmpeg',
                '-stream_loop', '-1',
                '-i', str(processed_clips[0]),
                '-t', str(duration),
                '-c:v', 'libx264',
                '-preset', 'ultrafast',
                '-y',
                str(output_path),
                '-loglevel', 'error'
            ]
            subprocess.run(cmd, check=True, timeout=60)
            return output_path
        
        concat_file = self.output_dir / "concat_list.txt"
        with open(concat_file, 'w') as f:
            for clip in processed_clips:
                f.write(f"file '{Path(clip).resolve()}'\n")
        
        temp_concat = self.output_dir / "temp_concat.mp4"
        cmd_concat = [
            'ffmpeg',
            '-f', 'concat',
            '-safe', '0',
            '-i', str(concat_file),
            '-c:v', 'libx264',
            '-preset', 'ultrafast',
            '-y',
            str(temp_concat),
            '-loglevel', 'error'
        ]
        subprocess.run(cmd_concat, check=True, timeout=120)
        
        cmd_loop = [
            'ffmpeg',
            '-stream_loop', '-1',
            '-i', str(temp_concat),
            '-t', str(duration),
            '-c:v', 'libx264',
            '-preset', 'ultrafast',
            '-y',
            str(output_path),
            '-loglevel', 'error'
        ]
        subprocess.run(cmd_loop, check=True, timeout=120)
        
        if temp_concat.exists():
            temp_concat.unlink()
        
        return output_path
    
    def process_media_file(self, media_file, idx):
        """Xử lý media file"""
        output_path = self.output_dir / f"clip_{idx}.mp4"
        
        if not os.path.exists(media_file):
            return None
        
        ext = Path(media_file).suffix.lower()
        
        if ext in ['.jpg', '.jpeg', '.png', '.gif']:
            cmd = [
                'ffmpeg',
                '-loop', '1',
                '-i', media_file,
                '-vf', f'scale={self.width}:{self.height}:force_original_aspect_ratio=decrease,pad={self.width}:{self.height}:(ow-iw)/2:(oh-ih)/2,setsar=1',
                '-c:v', 'libx264',
                '-t', '3',
                '-pix_fmt', 'yuv420p',
                '-y',
                str(output_path),
                '-loglevel', 'error'
            ]
        elif ext in ['.mp4', '.avi', '.mov', '.mkv']:
            cmd = [
                'ffmpeg',
                '-i', media_file,
                '-vf', f'scale={self.width}:{self.height}:force_original_aspect_ratio=decrease,pad={self.width}:{self.height}:(ow-iw)/2:(oh-ih)/2,setsar=1',
                '-c:v', 'libx264',
                '-t', '3',
                '-pix_fmt', 'yuv420p',
                '-an',
                '-y',
                str(output_path),
                '-loglevel', 'error'
            ]
        else:
            return None
        
        try:
            subprocess.run(cmd, check=True, timeout=30)
            return output_path
        except:
            return None
    
    def render_final_video_with_media(self, bg_video_path, title_path, audio_path, subtitle_path, duration):
        """Render video cuối cùng"""
        output_path = self.output_dir / "final_output.mp4"
        
        cmd = [
            'ffmpeg',
            '-i', str(bg_video_path),
            '-loop', '1', '-i', str(title_path),
            '-i', str(audio_path),
            '-filter_complex',
        ]
        
        if subtitle_path:
            sub_path_escaped = str(subtitle_path).replace('\\', '/').replace(':', '\\:')
            filter_str = (
                f"[0:v][1:v]overlay=0:0:enable='between(t,0,5)'[v1];"
                f"[v1]subtitles={sub_path_escaped}[outv]"
            )
            cmd.extend([filter_str, '-map', '[outv]'])
        else:
            filter_str = "[0:v][1:v]overlay=0:0:enable='between(t,0,5)'[outv]"
            cmd.extend([filter_str, '-map', '[outv]'])
        
        cmd.extend([
            '-map', '2:a',
            '-c:v', 'libx264',
            '-preset', 'ultrafast',
            '-crf', '23',
            '-c:a', 'aac',
            '-b:a', '128k',
            '-t', str(duration),
            '-y',
            str(output_path),
            '-loglevel', 'error'
        ])
        
        print(f"[Pipeline] Running final render...")
        subprocess.run(cmd, check=True)
        
        return output_path

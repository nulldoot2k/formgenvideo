import os
from pathlib import Path
import subprocess
from gtts import gTTS
from PIL import Image, ImageDraw, ImageFont
import numpy as np
import re
import warnings
import random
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
        
        # Subtitle size mapping
        self.subtitle_sizes = {
            'small': 14,
            'medium': 18,
            'large': 22
        }
    
    def create_video(self):
        """Tạo video với các tính năng nâng cao"""
        try:
            print(f"[Pipeline] === BẮT ĐẦU TẠO VIDEO V2.0 ===")
            
            # 1. Tạo audio với voice type
            print(f"[Pipeline] 1. Tạo audio với voice type...")
            audio_path = self.create_audio_with_voice_type()
            print(f"[Pipeline] ✓ Audio: {audio_path}")
            
            # 2. Lấy duration
            duration = self.get_audio_duration(audio_path)
            print(f"[Pipeline] Duration: {duration:.2f}s")
            
            # 3. Kiểm tra có media files không
            has_media = len(self.data.get('media_files', [])) > 0
            
            if has_media:
                print(f"[Pipeline] 2. Xử lý {len(self.data['media_files'])} media files...")
                bg_video_path = self.create_media_slideshow(duration)
                print(f"[Pipeline] ✓ Media slideshow: {bg_video_path}")
            else:
                print(f"[Pipeline] 2. Tạo background mặc định...")
                bg_path = self.create_background()
                bg_video_path = self.convert_image_to_video(bg_path, duration)
                print(f"[Pipeline] ✓ Background video: {bg_video_path}")
            
            # 4. Tạo subtitle file (nếu bật)
            subtitle_path = None
            if self.data['enable_subtitle']:
                print(f"[Pipeline] 3. Tạo subtitle thông minh...")
                subtitle_path = self.create_smart_subtitle_file(duration)
                print(f"[Pipeline] ✓ Subtitle: {subtitle_path}")
            
            # 5. Tạo title overlay
            print(f"[Pipeline] 4. Tạo title overlay...")
            title_path = self.create_title_image()
            print(f"[Pipeline] ✓ Title: {title_path}")
            
            # 6. Render video với ffmpeg
            print(f"[Pipeline] 5. Render video với ffmpeg...")
            output_path = self.render_final_video_with_media(bg_video_path, title_path, audio_path, subtitle_path, duration)
            
            print(f"[Pipeline] ✓✓✓ VIDEO HOÀN THÀNH: {output_path}")
            return output_path
            
        except Exception as e:
            print(f"[Pipeline] ✗✗✗ LỖI: {e}")
            import traceback
            traceback.print_exc()
            raise
    
    def create_audio_with_voice_type(self):
        """Tạo audio với voice type (hiện tại gtts chỉ hỗ trợ standard, nhưng có thể mở rộng)"""
        audio_path = self.output_dir / "voice.mp3"
        
        # gTTS hiện tại không hỗ trợ voice type khác nhau trực tiếp
        # Nhưng có thể điều chỉnh bằng pitch và tempo sau này
        tts = gTTS(text=self.data['content'], lang='vi', slow=False)
        tts.save(str(audio_path))
        
        # Điều chỉnh tốc độ
        if self.data['voice_speed'] != 1.0:
            speed_audio = self.output_dir / "voice_speed.mp3"
            cmd = [
                'ffmpeg', '-i', str(audio_path),
                '-filter:a', f'atempo={self.data["voice_speed"]}',
                '-y', str(speed_audio),
                '-loglevel', 'error'
            ]
            subprocess.run(cmd, check=True)
            audio_path = speed_audio
        
        # Áp dụng voice type effect (nếu cần)
        audio_path = self.apply_voice_type_effect(audio_path)
        
        return audio_path
    
    def apply_voice_type_effect(self, audio_path):
        """Áp dụng hiệu ứng dựa trên voice type"""
        voice_type = self.data.get('voice_type', 'standard')
        
        if voice_type == 'standard':
            return audio_path
        
        output_path = self.output_dir / f"voice_{voice_type}.mp3"
        
        # Áp dụng các filter khác nhau cho từng voice type
        if voice_type == 'young':
            # Giọng trẻ: tăng pitch nhẹ
            filter_str = 'asetrate=48000*1.1,aresample=48000'
        elif voice_type == 'mature':
            # Giọng trưởng thành: giảm pitch nhẹ
            filter_str = 'asetrate=48000*0.95,aresample=48000'
        elif voice_type == 'robot':
            # Giọng robot: thêm hiệu ứng cơ khí
            filter_str = 'vibrato=f=5:d=0.5'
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
    
    def create_background(self):
        """Tạo background image"""
        bg_path = self.output_dir / "bg.png"
        img = Image.new('RGB', (self.width, self.height), color='white')
        
        draw = ImageDraw.Draw(img)
        try:
            font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 32)
        except:
            font = ImageFont.load_default()
        
        # Vẽ watermark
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
    
    def create_smart_subtitle_file(self, duration):
        """Tạo subtitle file với phân đoạn thông minh theo câu"""
        subtitle_path = self.output_dir / "subtitles.ass"
        
        content = self.data['content']
        segments = self.segment_text_intelligently(content)
        total_chars = sum(len(seg) for seg in segments)
        
        # Lấy cấu hình subtitle
        position = self.data.get('subtitle_position', 'bottom')
        size = self.subtitle_sizes.get(self.data.get('subtitle_size', 'medium'), 20)
        color = self.subtitle_colors.get(self.data.get('subtitle_color', 'white'), '&H00FFFFFF')
        
        # Xác định alignment và margin dựa trên position
        if position == 'bottom':
            alignment = 2  # Bottom center
            margin_v = 15
        elif position == 'top':
            alignment = 8  # Top center
            margin_v = 15
        else:  # middle
            alignment = 5  # Middle center
            margin_v = 0
        
        # Header ASS file
        ass_content = f"""[Script Info]
Title: Video Subtitles v2.0
ScriptType: v4.00+

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Arial,{size},{color},&H000000FF,&H00000000,&H80000000,0,0,0,0,100,100,0,0,1,1.5,0,{alignment},10,10,{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
        
        current_time = 0
        for segment in segments:
            segment_duration = (len(segment) / total_chars) * duration
            segment_duration = max(1.5, segment_duration)
            
            start_time = self.format_ass_time(current_time)
            end_time = self.format_ass_time(current_time + segment_duration)
            
            clean_segment = segment.strip()
            ass_content += f"Dialogue: 0,{start_time},{end_time},Default,,0,0,0,,{clean_segment}\n"
            
            current_time += segment_duration
        
        with open(subtitle_path, 'w', encoding='utf-8') as f:
            f.write(ass_content)
        
        return subtitle_path
    
    def segment_text_intelligently(self, text):
        """Phân đoạn text thành các câu/cụm từ có nghĩa"""
        sentences = re.split(r'([.!?]+)', text)
        
        segments = []
        current_segment = ""
        
        for i, part in enumerate(sentences):
            if not part.strip():
                continue
            
            if re.match(r'^[.!?]+$', part):
                current_segment += part
                if current_segment.strip():
                    segments.append(current_segment.strip())
                current_segment = ""
            else:
                if len(part) > 80:
                    sub_parts = re.split(r'([,;])', part)
                    for j, sub_part in enumerate(sub_parts):
                        if not sub_part.strip():
                            continue
                        
                        if re.match(r'^[,;]$', sub_part):
                            current_segment += sub_part
                            if len(current_segment.strip()) > 30:
                                segments.append(current_segment.strip())
                                current_segment = ""
                        else:
                            current_segment += sub_part
                else:
                    current_segment += part
        
        if current_segment.strip():
            segments.append(current_segment.strip())
        
        # Merge các segment quá ngắn
        merged_segments = []
        temp_segment = ""
        
        for segment in segments:
            temp_segment += (" " if temp_segment else "") + segment
            
            if len(temp_segment) > 20 or segment == segments[-1]:
                merged_segments.append(temp_segment.strip())
                temp_segment = ""
        
        return merged_segments if merged_segments else [text]
    
    def format_ass_time(self, seconds):
        """Format time cho ASS subtitle"""
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        secs = int(seconds % 60)
        centisecs = int((seconds % 1) * 100)
        return f"{hours}:{minutes:02d}:{secs:02d}.{centisecs:02d}"
    
    def create_title_image(self):
        """Tạo title image overlay"""
        title_path = self.output_dir / "title.png"
        
        img = Image.new('RGBA', (self.width, self.height), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        
        # Lấy font từ config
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
            
            # Stroke (viền đen)
            for ox in range(-3, 4):
                for oy in range(-3, 4):
                    if ox != 0 or oy != 0:
                        draw.text((x + ox, y + oy), line, font=font, fill=(0, 0, 0, 255))
            
            # Text chính
            draw.text((x, y), line, font=font, fill=(255, 255, 255, 255))
            y += 70
        
        img.save(title_path)
        return title_path
    
    def render_final_video(self, bg_path, title_path, audio_path, subtitle_path, duration):
        """Render video cuối cùng với ffmpeg"""
        output_path = self.output_dir / "final_output.mp4"
        
        cmd = [
            'ffmpeg',
            '-loop', '1', '-i', str(bg_path),  # Background
            '-loop', '1', '-i', str(title_path),  # Title overlay
            '-i', str(audio_path),  # Audio
            '-filter_complex',
        ]
        
        # Build filter: overlay title lên background, thêm subtitle nếu có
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
            '-map', '2:a',  # Map audio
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
        
        print(f"[Pipeline] Running ffmpeg...")
        subprocess.run(cmd, check=True)
        
        return output_path
    
    def convert_image_to_video(self, image_path, duration):
        """Chuyển ảnh thành video với duration cụ thể"""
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
        """Tạo slideshow từ media files với transitions"""
        media_files = self.data.get('media_files', [])
        if not media_files:
            return None
        
        print(f"[Pipeline] Tạo slideshow từ {len(media_files)} files...")
        
        # Xử lý từng media file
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
            print(f"[Pipeline] ⚠ Không có clip nào hợp lệ, dùng background mặc định")
            bg_path = self.create_background()
            return self.convert_image_to_video(bg_path, duration)
        
        print(f"[Pipeline] Đã xử lý thành công {len(processed_clips)}/{len(media_files)} files")
        
        # Tính thời gian cho mỗi clip
        clip_duration = max(2.0, duration / len(processed_clips))  # Tối thiểu 2s mỗi clip
        
        # Tạo video slideshow đơn giản
        output_path = self.output_dir / "slideshow.mp4"
        
        # Nếu chỉ có 1 clip, chỉ cần loop nó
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
        
        # Nhiều clips: tạo concat list
        concat_file = self.output_dir / "concat_list.txt"
        with open(concat_file, 'w') as f:
            for clip in processed_clips:
                f.write(f"file '{clip}'\n")
        
        # Concat và loop để đủ duration
        cmd = [
            'ffmpeg',
            '-f', 'concat',
            '-safe', '0',
            '-stream_loop', '-1',
            '-i', str(concat_file),
            '-t', str(duration),
            '-c:v', 'libx264',
            '-preset', 'ultrafast',
            '-y',
            str(output_path),
            '-loglevel', 'error'
        ]
        
        subprocess.run(cmd, check=True, timeout=120)
        return output_path
    
    def process_media_file(self, media_file, idx):
        """Xử lý từng media file (ảnh hoặc video)"""
        output_path = self.output_dir / f"clip_{idx}.mp4"
        
        # Kiểm tra file tồn tại
        if not os.path.exists(media_file):
            print(f"[Pipeline] ⚠ File không tồn tại: {media_file}")
            return None
        
        # Kiểm tra loại file
        ext = Path(media_file).suffix.lower()
        
        if ext in ['.jpg', '.jpeg', '.png', '.gif']:
            # Xử lý ảnh: resize và convert sang video 3s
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
            # Xử lý video: resize và cắt 3s
            cmd = [
                'ffmpeg',
                '-i', media_file,
                '-vf', f'scale={self.width}:{self.height}:force_original_aspect_ratio=decrease,pad={self.width}:{self.height}:(ow-iw)/2:(oh-ih)/2,setsar=1',
                '-c:v', 'libx264',
                '-t', '3',
                '-pix_fmt', 'yuv420p',
                '-an',  # Loại bỏ audio từ video gốc
                '-y',
                str(output_path),
                '-loglevel', 'error'
            ]
        else:
            print(f"[Pipeline] ⚠ Định dạng không hỗ trợ: {ext}")
            return None
        
        try:
            subprocess.run(cmd, check=True, timeout=30)
            return output_path
        except Exception as e:
            print(f"[Pipeline] ⚠ Lỗi xử lý file {media_file}: {e}")
            return None
    
    def render_final_video_with_media(self, bg_video_path, title_path, audio_path, subtitle_path, duration):
        """Render video cuối cùng với media background"""
        output_path = self.output_dir / "final_output.mp4"
        
        cmd = [
            'ffmpeg',
            '-i', str(bg_video_path),  # Background video (từ media hoặc default)
            '-loop', '1', '-i', str(title_path),  # Title overlay
            '-i', str(audio_path),  # Audio
            '-filter_complex',
        ]
        
        # Build filter: overlay title lên background video, thêm subtitle nếu có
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
            '-map', '2:a',  # Map audio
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
        
        print(f"[Pipeline] Running final ffmpeg render...")
        subprocess.run(cmd, check=True)
        
        return output_path

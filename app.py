from flask import Flask, render_template, request, jsonify, send_file
import os
import uuid
import json
import redis
from werkzeug.utils import secure_filename
import time
from pathlib import Path
import shutil

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 500 * 1024 * 1024  # 500MB
app.config['UPLOAD_FOLDER'] = 'data/uploads'
app.config['OUTPUT_FOLDER'] = 'data/outputs'

# Khởi tạo Redis với retry logic
def get_redis_client():
    max_retries = 5
    for i in range(max_retries):
        try:
            client = redis.Redis(
                host='redis', 
                port=6379, 
                db=0, 
                decode_responses=True,
                socket_connect_timeout=5,
                socket_timeout=5
            )
            client.ping()
            print("✓ Kết nối Redis thành công")
            return client
        except redis.ConnectionError as e:
            print(f"✗ Thử kết nối Redis lần {i+1}/{max_retries}...")
            if i < max_retries - 1:
                time.sleep(2)
            else:
                raise Exception(f"Không thể kết nối Redis sau {max_retries} lần thử")

redis_client = get_redis_client()

# Tạo thư mục cần thiết
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
os.makedirs(app.config['OUTPUT_FOLDER'], exist_ok=True)

ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'mp4', 'avi', 'mov', 'mkv'}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/create-video', methods=['POST'])
def create_video():
    try:
        # Tạo job_id unique
        job_id = str(uuid.uuid4())
        
        # Tạo thư mục output cho job
        job_output_dir = os.path.join(app.config['OUTPUT_FOLDER'], job_id)
        os.makedirs(job_output_dir, exist_ok=True)
        
        # Lấy dữ liệu từ form
        data = {
            'job_id': job_id,
            'orientation': request.form.get('orientation', 'horizontal'),
            'title': request.form.get('title', '').strip(),
            'content': request.form.get('content', '').strip(),
            'font_style': request.form.get('font_style', 'arial'),
            'transition_effect': request.form.get('transition_effect', 'none'),
            'enable_subtitle': request.form.get('enable_subtitle') == 'on',
            'voice_gender': request.form.get('voice_gender', 'male'),
            'voice_speed': float(request.form.get('voice_speed', 1.0)),
            'media_files': []
        }
        
        # Validate input
        if not data['title']:
            return jsonify({
                'success': False,
                'message': 'Tiêu đề không được để trống'
            }), 400
        
        if not data['content'] or len(data['content']) < 10:
            return jsonify({
                'success': False,
                'message': 'Nội dung phải dài hơn 10 ký tự'
            }), 400
        
        # Xử lý upload media files
        if 'media' in request.files:
            files = request.files.getlist('media')
            for file in files:
                if file and file.filename and allowed_file(file.filename):
                    filename = secure_filename(file.filename)
                    unique_filename = f"{job_id}_{filename}"
                    filepath = os.path.join(app.config['UPLOAD_FOLDER'], unique_filename)
                    file.save(filepath)
                    data['media_files'].append(filepath)
                    print(f"✓ Uploaded: {filepath}")
        
        # Lưu job vào Redis
        redis_client.setex(
            f"job:{job_id}", 
            3600, 
            json.dumps(data, ensure_ascii=False)
        )
        redis_client.setex(f"job:{job_id}:status", 3600, "pending")
        redis_client.setex(
            f"job:{job_id}:progress", 
            3600, 
            json.dumps({'percent': 0, 'msg': 'Đang chờ xử lý...'}, ensure_ascii=False)
        )
        
        # Đẩy job vào queue
        redis_client.lpush("video_queue", job_id)
        
        print(f"✓ Job {job_id} đã được tạo và thêm vào queue")
        
        return jsonify({
            'success': True,
            'job_id': job_id,
            'message': 'Job đã được tạo và đang chờ xử lý'
        })
        
    except Exception as e:
        print(f"✗ Lỗi create_video: {e}")
        import traceback
        traceback.print_exc()
        
        return jsonify({
            'success': False,
            'message': f'Lỗi: {str(e)}'
        }), 500

@app.route('/job-status/<job_id>')
def job_status(job_id):
    try:
        status = redis_client.get(f"job:{job_id}:status")
        progress_json = redis_client.get(f"job:{job_id}:progress")
        
        if not status:
            return jsonify({
                'success': False,
                'message': 'Job không tồn tại'
            }), 404
        
        progress = json.loads(progress_json) if progress_json else {
            'percent': 0, 
            'msg': 'Unknown'
        }
        
        return jsonify({
            'success': True,
            'job_id': job_id,
            'status': status,
            'progress': progress
        })
        
    except Exception as e:
        print(f"✗ Lỗi job_status: {e}")
        return jsonify({
            'success': False,
            'message': str(e)
        }), 500

@app.route('/cancel-job/<job_id>', methods=['POST'])
def cancel_job(job_id):
    try:
        # Đánh dấu job là cancelled
        redis_client.setex(f"job:{job_id}:status", 3600, "cancelled")
        redis_client.setex(
            f"job:{job_id}:progress", 
            3600, 
            json.dumps({'percent': 0, 'msg': 'Đã hủy'}, ensure_ascii=False)
        )
        
        # Xóa khỏi queue nếu đang chờ
        redis_client.lrem("video_queue", 0, job_id)
        
        # Xóa file outputs
        job_output_dir = os.path.join(app.config['OUTPUT_FOLDER'], job_id)
        if os.path.exists(job_output_dir):
            shutil.rmtree(job_output_dir)
            print(f"✓ Đã xóa output dir: {job_output_dir}")
        
        # Xóa uploaded media files
        job_data_json = redis_client.get(f"job:{job_id}")
        if job_data_json:
            job_data = json.loads(job_data_json)
            for media_file in job_data.get('media_files', []):
                if os.path.exists(media_file):
                    os.remove(media_file)
                    print(f"✓ Đã xóa media: {media_file}")
        
        print(f"✓ Job {job_id} đã được hủy và dọn dẹp")
        
        return jsonify({
            'success': True,
            'message': 'Job đã được hủy và dữ liệu đã được xóa'
        })
        
    except Exception as e:
        print(f"✗ Lỗi cancel_job: {e}")
        return jsonify({
            'success': False,
            'message': str(e)
        }), 500

@app.route('/preview/<job_id>')
def preview_video(job_id):
    try:
        video_path = os.path.join(app.config['OUTPUT_FOLDER'], job_id, 'final_output.mp4')
        
        if not os.path.exists(video_path):
            return "Video chưa sẵn sàng hoặc không tồn tại", 404
        
        return send_file(video_path, mimetype='video/mp4')
        
    except Exception as e:
        print(f"✗ Lỗi preview_video: {e}")
        return str(e), 500

@app.route('/download/<job_id>')
def download_video(job_id):
    try:
        video_path = os.path.join(app.config['OUTPUT_FOLDER'], job_id, 'final_output.mp4')
        
        if not os.path.exists(video_path):
            return "Video không tồn tại", 404
        
        return send_file(
            video_path,
            mimetype='video/mp4',
            as_attachment=True,
            download_name=f'video_{job_id}.mp4'
        )
        
    except Exception as e:
        print(f"✗ Lỗi download_video: {e}")
        return str(e), 500

@app.route('/health')
def health():
    """Health check endpoint"""
    try:
        redis_client.ping()
        queue_length = redis_client.llen("video_queue")
        
        return jsonify({
            'status': 'healthy',
            'redis': 'connected',
            'queue_length': queue_length
        })
    except Exception as e:
        return jsonify({
            'status': 'unhealthy',
            'error': str(e)
        }), 500

if __name__ == '__main__':
    print("""
╔═══════════════════════════════════════╗
║   VIDEO GENERATOR MASTER SERVER      ║
║   Port: 5000                         ║
║   Mode: Development                  ║
╚═══════════════════════════════════════╝
    """)
    
    app.run(host='0.0.0.0', port=5000, debug=True, threaded=True)

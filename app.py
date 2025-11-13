import os
import uuid
import shutil

from flask import Flask, render_template, request, jsonify, send_file
from werkzeug.utils import secure_filename

from redis import Redis
from rq import Queue, Retry
from rq.job import Job
from rq.command import send_stop_job_command

from video_processor import VideoProcessor

app = Flask(__name__)

BASE_DATA_DIR = "data"
JOBS_DIR = os.path.join(BASE_DATA_DIR, "jobs")
os.makedirs(JOBS_DIR, exist_ok=True)

redis_conn = Redis(
    host=os.environ.get("REDIS_HOST", "redis"),
    port=int(os.environ.get("REDIS_PORT", 6379)),
    db=0,
)

q = Queue("video_jobs", connection=redis_conn)

ALLOWED_EXT = {"png", "jpg", "jpeg", "mp4", "avi", "mov"}


def allowed_file(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXT


def run_job(params: dict) -> str:
    """
    Hàm thực thi trong worker RQ.
    Tạo video + cập nhật progress.
    """
    from rq import get_current_job

    job = get_current_job()

    def progress(step: int, percent: float, msg: str):
        # Nếu user đã bấm cancel
        if job.meta.get("cancel", False):
            job.meta["progress"] = {
                "percent": percent,
                "msg": "Đã huỷ theo yêu cầu người dùng",
            }
            job.save_meta()
            raise Exception("Job cancelled by user")

        job.meta["progress"] = {"percent": float(percent), "msg": msg}
        job.save_meta()

    processor = VideoProcessor(progress_callback=progress, **params)
    output_path = processor.create_video()

    job.meta["result"] = output_path
    job.save_meta()
    return output_path


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/create-video", methods=["POST"])
def create_video():
    """
    Nhận form, lưu file vào thư mục job riêng,
    enqueue job với timeout & retry.
    """
    # Thư mục riêng cho từng job (để dễ cleanup khi cancel)
    work_id = str(uuid.uuid4())
    work_dir = os.path.join(JOBS_DIR, work_id)
    os.makedirs(work_dir, exist_ok=True)

    media_dir = os.path.join(work_dir, "media")
    os.makedirs(media_dir, exist_ok=True)

    media_files = []
    if "media" in request.files:
        for f in request.files.getlist("media"):
            if f and allowed_file(f.filename):
                fname = secure_filename(f.filename)
                path = os.path.join(media_dir, fname)
                f.save(path)
                media_files.append(path)

    title = (request.form.get("title") or "").strip()
    content = (request.form.get("content") or "").strip()
    orientation = request.form.get("orientation", "horizontal")
    voice_gender = request.form.get("voice_gender", "male")
    font_style = request.form.get("font_style", "arial")
    transition_effect = request.form.get("transition_effect", "fade")
    enable_subtitle = request.form.get("enable_subtitle") == "on"

    try:
        voice_speed = float(request.form.get("voice_speed", 1.0))
        if voice_speed <= 0:
            voice_speed = 1.0
    except ValueError:
        voice_speed = 1.0

    params = dict(
        orientation=orientation,
        title=title,
        content=content,
        media_files=media_files,
        voice_gender=voice_gender,
        font_style=font_style,
        transition_effect=transition_effect,
        enable_subtitle=enable_subtitle,
        output_folder=work_dir,
        voice_speed=voice_speed,
    )

    # Enqueue job với timeout & retry
    job = q.enqueue(
        "app.run_job",
        params,
        job_timeout=1800,  # 30 phút, tuỳ bạn chỉnh
        retry=Retry(max=3, interval=[5, 15, 30]),
    )

    # Lưu work_dir vào meta để cancel/cleanup
    job.meta["work_dir"] = work_dir
    job.meta["progress"] = {"percent": 0, "msg": "Đang xếp hàng chờ xử lý..."}
    job.save_meta()

    return jsonify({"success": True, "job_id": job.id})


@app.route("/job-status/<job_id>")
def job_status(job_id):
    """Cho frontend poll tình trạng job."""
    try:
        job = Job.fetch(job_id, connection=redis_conn)
    except Exception:
        return jsonify({"success": False, "message": "Job không tồn tại"}), 404

    data = {
        "success": True,
        "status": job.get_status(),
        "progress": job.meta.get(
            "progress", {"percent": 0, "msg": "Đang chuẩn bị xử lý..."}
        ),
    }

    if job.is_finished:
        data["result"] = job.meta.get("result")
        # nếu muốn: CLEANUP media tạm nhưng GIỮ video
        work_dir = job.meta.get("work_dir")
        if work_dir:
            for f in os.listdir(work_dir):
                if not f.endswith(".mp4"):  # giữ video đầu ra
                    try:
                        os.remove(os.path.join(work_dir, f))
                    except:
                        pass

    if job.is_failed:
        data["error"] = job.exc_info
        # cleanup khi job failed
        work_dir = job.meta.get("work_dir")
        if work_dir and os.path.exists(work_dir):
            shutil.rmtree(work_dir, ignore_errors=True)

    return jsonify(data)


@app.route("/cancel-job/<job_id>", methods=["POST"])
def cancel_job(job_id):
    """
    Hủy job:
    - Gửi lệnh stop cho worker
    - Đặt cờ cancel để VideoProcessor dừng sớm
    - Xoá thư mục work_dir (audio, hình, video tạm)
    """
    try:
        job = Job.fetch(job_id, connection=redis_conn)
    except Exception:
        return jsonify({"success": False, "message": "Job không tồn tại"}), 404

    # Đặt cờ cancel để callback progress biết
    job.meta["cancel"] = True
    job.save_meta()

    # Gửi lệnh stop tới worker (nếu đang chạy)
    try:
        send_stop_job_command(redis_conn, job_id)
    except Exception:
        pass

    # Xoá thư mục làm việc (temp files)
    work_dir = job.meta.get("work_dir")
    if work_dir and os.path.exists(work_dir):
        shutil.rmtree(work_dir, ignore_errors=True)

    return jsonify({"success": True})


@app.route("/video/<path:filename>")
def preview(filename):
    """
    Preview video: filename là path tương đối dưới data/jobs.
    """
    path = os.path.join(JOBS_DIR, filename)
    if not os.path.exists(path):
        return jsonify({"error": "File không tồn tại"}), 404
    return send_file(path, mimetype="video/mp4")


@app.route("/download/<path:filename>")
def download(filename):
    path = os.path.join(JOBS_DIR, filename)
    if not os.path.exists(path):
        return jsonify({"error": "File không tồn tại"}), 404
    return send_file(path, as_attachment=True)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)

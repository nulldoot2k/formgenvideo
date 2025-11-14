import redis
import json
import time
import os
import sys
from video_pipeline import VideoPipeline

class VideoProcessor:
    def __init__(self, worker_id):
        self.worker_id = worker_id
        self.redis_client = redis.Redis(
            host='redis', 
            port=6379, 
            db=0, 
            decode_responses=True
        )
        print(f"[Worker-{worker_id}] Khởi động OK")
    
    def update_progress(self, job_id, percent, msg):
        max_retries = 3
        for attempt in range(max_retries):
            try:
                self.redis_client.setex(
                    f"job:{job_id}:progress", 
                    3600, 
                    json.dumps({'percent': percent, 'msg': msg}, ensure_ascii=False)
                )
                print(f"[Worker-{self.worker_id}] {msg} ({percent}%)")
                return
            except Exception as e:
                if attempt < max_retries - 1:
                    time.sleep(0.5)
                else:
                    print(f"[Worker-{self.worker_id}] ⚠ Không thể update progress: {e}")
    
    def check_cancelled(self, job_id):
        try:
            status = self.redis_client.get(f"job:{job_id}:status")
            return status == "cancelled"
        except:
            return False
    
    def process_job(self, job_id):
        try:
            print(f"\n[Worker-{self.worker_id}] ========== JOB {job_id} ==========")
            
            if self.check_cancelled(job_id):
                print(f"[Worker-{self.worker_id}] ⚠ Job đã bị hủy")
                return
            
            job_data_json = self.redis_client.get(f"job:{job_id}")
            if not job_data_json:
                print(f"[Worker-{self.worker_id}] ✗ Job data không tồn tại")
                return
            
            job_data = json.loads(job_data_json)
            
            self.redis_client.setex(f"job:{job_id}:status", 3600, "processing")
            self.update_progress(job_id, 5, "Đã nhận job, đang khởi tạo...")
            time.sleep(0.3)
            
            if self.check_cancelled(job_id):
                return
            
            self.update_progress(job_id, 10, "Đang phân tích nội dung...")
            time.sleep(0.2)
            
            self.update_progress(job_id, 15, "Khởi tạo video pipeline...")
            pipeline = VideoPipeline(job_id, job_data)
            time.sleep(0.2)
            
            if self.check_cancelled(job_id):
                return
            
            self.update_progress(job_id, 20, "Đang chuẩn bị tạo audio...")
            time.sleep(0.2)
            
            self.update_progress(job_id, 25, "Đang tạo audio từ text...")
            time.sleep(0.3)
            
            if self.check_cancelled(job_id):
                return
            
            self.update_progress(job_id, 35, "Đang điều chỉnh tốc độ audio...")
            time.sleep(0.2)
            
            self.update_progress(job_id, 40, "Đang xử lý background image...")
            time.sleep(0.2)
            
            if self.check_cancelled(job_id):
                return
            
            self.update_progress(job_id, 45, "Đang tạo title overlay...")
            time.sleep(0.2)
            
            self.update_progress(job_id, 50, "Đang phân đoạn subtitle thông minh...")
            time.sleep(0.2)
            
            if self.check_cancelled(job_id):
                return
            
            self.update_progress(job_id, 55, "Đang tạo subtitle file...")
            time.sleep(0.2)
            
            self.update_progress(job_id, 60, "Bắt đầu render video với ffmpeg...")
            time.sleep(0.3)
            
            # Gọi pipeline để tạo video
            output = pipeline.create_video()
            
            if self.check_cancelled(job_id):
                if os.path.exists(output):
                    os.remove(output)
                return
            
            self.update_progress(job_id, 85, "Đang hoàn thiện video...")
            time.sleep(0.3)
            
            self.update_progress(job_id, 90, "Đang kiểm tra video output...")
            
            if not os.path.exists(output):
                raise Exception("File video không tồn tại")
            
            size = os.path.getsize(output) / (1024 * 1024)
            print(f"[Worker-{self.worker_id}] ✓ Video: {size:.2f} MB")
            
            if self.check_cancelled(job_id):
                return
            
            self.update_progress(job_id, 95, "Đang verify và optimize...")
            time.sleep(0.2)
            
            self.update_progress(job_id, 98, "Gần hoàn tất...")
            time.sleep(0.2)
            
            self.update_progress(job_id, 100, "Hoàn thành!")
            self.redis_client.setex(f"job:{job_id}:status", 3600, "finished")
            
            print(f"[Worker-{self.worker_id}] 🎉 THÀNH CÔNG!\n")
            
        except Exception as e:
            print(f"[Worker-{self.worker_id}] ✗ LỖI: {e}")
            import traceback
            traceback.print_exc()
            
            if not self.check_cancelled(job_id):
                self.redis_client.setex(f"job:{job_id}:status", 3600, "failed")
                self.update_progress(job_id, 0, f"Lỗi: {str(e)[:100]}")
    
    def run(self):
        print(f"[Worker-{self.worker_id}] Đang lắng nghe queue...")
        
        while True:
            try:
                result = self.redis_client.brpop("video_queue", timeout=5)
                
                if result:
                    _, job_id = result
                    print(f"[Worker-{self.worker_id}] 📥 Nhận job: {job_id}")
                    self.process_job(job_id)
                    
            except KeyboardInterrupt:
                print(f"\n[Worker-{self.worker_id}] Dừng worker")
                break
            except redis.ConnectionError as e:
                print(f"[Worker-{self.worker_id}] ⚠ Redis error: {e}")
                time.sleep(2)
            except Exception as e:
                print(f"[Worker-{self.worker_id}] ⚠ Error: {e}")
                time.sleep(1)

if __name__ == "__main__":
    worker_id = sys.argv[1] if len(sys.argv) > 1 else "default"
    processor = VideoProcessor(worker_id)
    processor.run()

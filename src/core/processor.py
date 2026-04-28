import cv2
import subprocess
import os

def get_face_center(video_path, time_s):
    cap = cv2.VideoCapture(video_path)
    fps = cap.get(cv2.CAP_PROP_FPS)
    cap.set(cv2.CAP_PROP_POS_FRAMES, int(time_s * fps))
    ret, frame = cap.read()
    cap.release()
    
    if not ret:
        return 0.5 # Default to center
    
    face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_default.xml')
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    faces = face_cascade.detectMultiScale(gray, 1.1, 4)
    
    if len(faces) > 0:
        # Get the largest face
        x, y, w, h = max(faces, key=lambda f: f[2] * f[3])
        return (x + w/2) / frame.shape[1]
    
    return 0.5

def extract_clip(input_path, output_path, start, end, crop_center=0.5):
    # Calculate crop for 9:16 from 16:9
    # Assume input is 1920x1080
    # 9:16 at 1080 height is 1080 * (9/16) = 607.5 wide
    # Let's just use ffmpeg to crop
    
    # We need to get actual dimensions
    probe = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=width,height', '-of', 'csv=s=x:p=0', input_path], capture_output=True, text=True)
    w, h = map(int, probe.stdout.strip().split('x'))
    
    target_w = int(h * (9/16))
    if target_w > w:
        target_w = w
        target_h = int(w * (16/9))
    else:
        target_h = h
        
    x_offset = int(crop_center * w - target_w / 2)
    x_offset = max(0, min(x_offset, w - target_w))
    
    y_offset = int((h - target_h) / 2)
    
    cmd = [
        'ffmpeg', '-y',
        '-ss', str(start),
        '-t', str(end - start),
        '-i', input_path,
        '-vf', f"crop={target_w}:{target_h}:{x_offset}:{y_offset},scale=1080:1920",
        '-c:v', 'libx264', '-crf', '18', '-preset', 'veryfast',
        '-c:a', 'copy',
        output_path
    ]
    subprocess.run(cmd)

if __name__ == "__main__":
    pass

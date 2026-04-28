import yt_dlp
import os

def _get_ffmpeg():
    try:
        from imageio_ffmpeg import get_ffmpeg_exe
        return get_ffmpeg_exe()
    except ImportError:
        return "ffmpeg"

def download_video(url, output_dir):
    output_path = os.path.join(output_dir, '%(id)s.%(ext)s')
    ffmpeg_path = _get_ffmpeg()
    
    ydl_opts = {
        'format': 'bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best',
        'outtmpl': output_path,
        'quiet': True,
        'no_warnings': True,
        'ffmpeg_location': ffmpeg_path
    }
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=False)
        target_file = ydl.prepare_filename(info)
        
        if os.path.exists(target_file):
            print(f"File already exists: {target_file}")
            return target_file, info.get('title', 'Unknown')
            
        info = ydl.extract_info(url, download=True)
        return ydl.prepare_filename(info), info.get('title', 'Unknown')

if __name__ == "__main__":
    # Test
    path, title = download_video("https://www.youtube.com/watch?v=dQw4w9WgXcQ", "D:/AI/clip-factory/work")
    print(f"Downloaded: {title} to {path}")

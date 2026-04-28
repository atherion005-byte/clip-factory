from faster_whisper import WhisperModel
import json
import os

def transcribe_video(video_path, model_size="base"):
    try:
        # Attempt CUDA first
        try:
            print(f"Attempting to initialize Whisper ({model_size}) with CUDA...")
            model = WhisperModel(model_size, device="cuda", compute_type="float16")
            print(f"Transcribing {video_path} on GPU...")
            segments, info = model.transcribe(video_path, beam_size=5, word_timestamps=True)
            # Exhaust the generator to catch errors early
            segments = list(segments)
        except BaseException as e:
            print(f"CUDA transcription failed: {str(e)}")
            print("Falling back to CPU mode with 'tiny' model...")
            model = WhisperModel("tiny", device="cpu", compute_type="int8")
            print(f"Transcribing {video_path} on CPU...")
            segments, info = model.transcribe(video_path, beam_size=5, word_timestamps=True)
            segments = list(segments)
            
        print(f"Detected language: {info.language} ({info.language_probability:.2f})")
        
        results = []
        seg_count = 0
        for segment in segments:
            seg_count += 1
            if seg_count % 5 == 0:
                print(f"Processed {seg_count} segments... (Current: {segment.start:.1f}s)")
                
            words = []
            for word in segment.words:
                words.append({
                    "word": word.word.strip(),
                    "start": word.start,
                    "end": word.end,
                    "probability": word.probability
                })
            
            results.append({
                "start": segment.start,
                "end": segment.end,
                "text": segment.text.strip(),
                "words": words
            })
            
        return results
    except BaseException as e:
        print(f"Critical error in transcription: {e}")
        raise e

if __name__ == "__main__":
    # Test (assuming a file exists)
    # res = transcribe_video("D:/AI/clip-factory/work/test.mp4")
    # print(json.dumps(res, indent=2))
    pass

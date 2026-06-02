import subprocess
from pathlib import Path


class VideoProcessor:
    def extract_audio(self, media_path: Path | None, output_dir: Path) -> Path | None:
        if not media_path or not media_path.exists():
            return None

        audio_path = output_dir / "audio.wav"
        if media_path.suffix.lower() in {".wav", ".mp3", ".m4a", ".opus", ".ogg"}:
            if media_path.suffix.lower() != ".wav":
                self._ffmpeg_convert(media_path, audio_path)
                return audio_path
            return media_path

        self._ffmpeg_convert(media_path, audio_path)
        return audio_path

    @staticmethod
    def _ffmpeg_convert(source: Path, target: Path) -> None:
        cmd = [
            "ffmpeg",
            "-y",
            "-i",
            str(source),
            "-vn",
            "-acodec",
            "pcm_s16le",
            "-ar",
            "16000",
            "-ac",
            "1",
            str(target),
        ]
        subprocess.run(cmd, check=True, capture_output=True)

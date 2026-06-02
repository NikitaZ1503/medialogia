from dataclasses import dataclass, field
from pathlib import Path

from app.config import get_settings


@dataclass
class TranscriptResult:
    language: str | None
    text: str
    segments: list[dict] = field(default_factory=list)


class WhisperTranscriber:
    _model = None

    @staticmethod
    def _resolve_runtime() -> tuple[str, str]:
        settings = get_settings()
        runtime = settings.whisper_runtime
        compute_type = settings.whisper_compute_type

        # faster-whisper использует ctranslate2: в нашей сборке доступны cuda/cpu.
        # Для "apple" используем стабильный CPU-режим, чтобы запускался на Mac без доп. правок.
        if runtime == "gpu":
            device = "cuda"
            if compute_type == "auto":
                compute_type = "float16"
        else:
            device = "cpu"
            if compute_type == "auto":
                compute_type = "int8"

        return device, compute_type

    def _get_model(self):
        if WhisperTranscriber._model is None:
            from faster_whisper import WhisperModel

            settings = get_settings()
            device, compute_type = self._resolve_runtime()
            WhisperTranscriber._model = WhisperModel(
                settings.whisper_model,
                device=device,
                compute_type=compute_type,
            )
        return WhisperTranscriber._model

    def transcribe(self, audio_path: Path | None) -> TranscriptResult:
        if not audio_path or not audio_path.exists():
            return TranscriptResult(language=None, text="")

        model = self._get_model()
        segments_iter, info = model.transcribe(str(audio_path), beam_size=5)
        segments = []
        parts: list[str] = []
        for seg in segments_iter:
            segments.append({"start": seg.start, "end": seg.end, "text": seg.text.strip()})
            parts.append(seg.text.strip())

        return TranscriptResult(
            language=getattr(info, "language", None),
            text=" ".join(parts).strip(),
            segments=segments,
        )

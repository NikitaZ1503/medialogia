import json
from dataclasses import dataclass, field

import httpx

from app.config import get_settings


@dataclass
class NLPAnalysisResult:
    summary: str
    topics: list
    sentiment: dict
    entities: dict
    key_points: list
    risks: list
    raw: dict = field(default_factory=dict)


class NLPAnalyzer:
    def analyze(self, text: str) -> NLPAnalysisResult:
        settings = get_settings()
        if not text.strip():
            return self._empty()

        if settings.llm_api_key and settings.llm_api_base:
            return self._analyze_llm(text)

        return self._analyze_stub(text)

    def _analyze_stub(self, text: str) -> NLPAnalysisResult:
        preview = text[:500] + ("..." if len(text) > 500 else "")
        return NLPAnalysisResult(
            summary=f"[stub] Первые символы транскрипта: {preview}",
            topics=["pending"],
            sentiment={"label": "neutral", "confidence": 0.5},
            entities={"persons": [], "organizations": [], "locations": []},
            key_points=[],
            risks=[],
            raw={"mode": "stub"},
        )

    SYSTEM_PROMPT = (
        "Ты — аналитик медиа-контента. Анализируешь транскрипт и возвращаешь СТРОГО "
        "валидный JSON на русском языке без пояснений и без markdown. Схема:\n"
        "{\n"
        '  "summary": "краткое содержание в 3-5 предложениях",\n'
        '  "topics": ["основные темы"],\n'
        '  "sentiment": {"label": "positive|neutral|negative", "confidence": 0.0-1.0},\n'
        '  "entities": {"persons": [], "organizations": [], "locations": []},\n'
        '  "key_points": ["ключевые тезисы"],\n'
        '  "risks": ["возможные риски, спорные/негативные моменты"]\n'
        "}"
    )

    def _analyze_llm(self, text: str) -> NLPAnalysisResult:
        settings = get_settings()
        payload = {
            "model": settings.llm_model,
            "messages": [
                {"role": "system", "content": self.SYSTEM_PROMPT},
                {"role": "user", "content": f"Транскрипт:\n\n{text[:12000]}"},
            ],
            "temperature": 0.2,
            "response_format": {"type": "json_object"},
        }
        headers = {"Authorization": f"Bearer {settings.llm_api_key}"}
        with httpx.Client(timeout=600.0) as client:
            resp = client.post(
                f"{settings.llm_api_base.rstrip('/')}/chat/completions",
                json=payload,
                headers=headers,
            )
            resp.raise_for_status()
            content = resp.json()["choices"][0]["message"]["content"]

        data = self._parse_json(content)
        entities = data.get("entities") or {}
        return NLPAnalysisResult(
            summary=data.get("summary", ""),
            topics=data.get("topics", []) or [],
            sentiment=data.get("sentiment", {}) or {},
            entities={
                "persons": entities.get("persons", []) or [],
                "organizations": entities.get("organizations", []) or [],
                "locations": entities.get("locations", []) or [],
            },
            key_points=data.get("key_points", []) or [],
            risks=data.get("risks", []) or [],
            raw=data,
        )

    @staticmethod
    def _parse_json(content: str) -> dict:
        try:
            return json.loads(content)
        except json.JSONDecodeError:
            start = content.find("{")
            end = content.rfind("}")
            if start != -1 and end != -1 and end > start:
                return json.loads(content[start : end + 1])
            raise

    @staticmethod
    def _empty() -> NLPAnalysisResult:
        return NLPAnalysisResult(
            summary="",
            topics=[],
            sentiment={"label": "neutral", "confidence": 0.0},
            entities={"persons": [], "organizations": [], "locations": []},
            key_points=[],
            risks=[],
        )

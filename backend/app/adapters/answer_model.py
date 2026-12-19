import time
from collections.abc import Iterator

import httpx
import openai

from app.adapters.ports import ModelCall, ModelError

MAIN_SILENCE_SECONDS = 4.0
BACKUP_SILENCE_SECONDS = 20.0
TEMPERATURE = 0.2
MAX_ANSWER_TOKENS = 1024


def _ms_since(started: float) -> int:
    return round((time.monotonic() - started) * 1000)


def _error_name(error: Exception) -> str:
    status = getattr(error, "status_code", None)
    return f"{type(error).__name__} {status}" if status else type(error).__name__


class NvidiaAnswerModel:
    def __init__(
        self,
        api_key: str,
        base_url: str,
        model: str,
        fallback_model: str,
        http_client: httpx.Client | None = None,
    ) -> None:
        self._client = openai.OpenAI(
            api_key=api_key,
            base_url=base_url,
            http_client=http_client,
            max_retries=0,
        )
        self._models = (
            (model, MAIN_SILENCE_SECONDS),
            (fallback_model, BACKUP_SILENCE_SECONDS),
        )

    def _request(
        self, model: str, silence_seconds: float, system: str, user: str, schema: dict
    ) -> Iterator[str]:
        response = self._client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            stream=True,
            temperature=TEMPERATURE,
            max_tokens=MAX_ANSWER_TOKENS,
            response_format={
                "type": "json_schema",
                "json_schema": {"name": "reply", "strict": True, "schema": schema},
            },
            extra_body={"chat_template_kwargs": {"enable_thinking": False}},
            timeout=silence_seconds,
        )
        for chunk in response:
            if chunk.choices and chunk.choices[0].delta.content:
                yield chunk.choices[0].delta.content

    def reply(self, system: str, user: str, schema: dict, calls: list[ModelCall]) -> str:
        for model, silence_seconds in self._models:
            started = time.monotonic()
            first_word_ms = None
            text = ""
            error = None
            try:
                for piece in self._request(model, silence_seconds, system, user, schema):
                    if first_word_ms is None:
                        first_word_ms = _ms_since(started)
                    text += piece
            except (openai.APIError, httpx.HTTPError) as caught:
                error = _error_name(caught)
            calls.append(ModelCall(model, first_word_ms, _ms_since(started), error))
            if error is None:
                return text
        raise ModelError(error)

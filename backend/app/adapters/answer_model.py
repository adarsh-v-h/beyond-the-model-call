from collections.abc import Iterator

import httpx
import httpx2
import openai

from app.adapters.ports import ModelError


class NvidiaAnswerModel:
    def __init__(
        self,
        api_key: str,
        base_url: str,
        model: str,
        fallback_model: str,
        http_client: httpx.Client | None = None,
    ) -> None:
        timeout = (httpx if http_client else httpx2).Timeout(20.0, connect=5.0)
        self._client = openai.OpenAI(
            api_key=api_key,
            base_url=base_url,
            http_client=http_client,
            max_retries=0,
            timeout=timeout,
        )
        self._models = [model, fallback_model]

    def _request(self, model: str, system: str, user: str) -> Iterator[str]:
        response = self._client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            stream=True,
            temperature=0.2,
            max_tokens=1024,
            extra_body={"chat_template_kwargs": {"enable_thinking": False}},
        )
        for chunk in response:
            if chunk.choices and chunk.choices[0].delta.content:
                yield chunk.choices[0].delta.content

    def stream(self, system: str, user: str, calls: list[str]) -> Iterator[str]:
        yielded = False
        for index, model in enumerate(self._models):
            calls.append(model)
            try:
                for text in self._request(model, system, user):
                    yielded = True
                    yield text
                return
            except (openai.APIError, httpx.HTTPError) as error:
                if yielded or index == len(self._models) - 1:
                    raise ModelError(str(error)) from error

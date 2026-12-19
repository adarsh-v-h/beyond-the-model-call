import json
from datetime import UTC, datetime, timedelta

import httpx
import numpy as np
import pytest

from app.adapters.answer_model import NvidiaAnswerModel
from app.adapters.clock import SystemClock
from app.adapters.embedder import FastEmbedEmbedder
from app.adapters.fakes import FakeAnswerModel, FakeClock, FakeEmbedder
from app.adapters.ports import ModelError
from app.parts import Parts, build_parts


def cosine(a, b):
    return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b)))


def test_fake_parts_are_chosen_in_one_place(settings):
    parts = build_parts(settings, fake=True)
    assert isinstance(parts, Parts)
    assert isinstance(parts.clock, FakeClock)
    assert isinstance(parts.embedder, FakeEmbedder)
    assert isinstance(parts.answer_model, FakeAnswerModel)


def test_real_embedder_loads_nothing_until_used(tmp_path):
    FastEmbedEmbedder("no-such/model", tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_fake_parts_start_on_a_fixed_day(settings):
    assert build_parts(settings, fake=True).clock.now() == datetime(2026, 12, 18, 9, 0, tzinfo=UTC)


def test_real_parts_are_chosen_without_loading_anything(settings):
    parts = build_parts(settings, fake=False)
    assert isinstance(parts.clock, SystemClock)
    assert isinstance(parts.embedder, FastEmbedEmbedder)
    assert isinstance(parts.answer_model, NvidiaAnswerModel)
    assert parts.embedder.model_name == settings.embedding_model


def test_system_clock_gives_utc_now():
    now = SystemClock().now()
    assert now.tzinfo is not None
    assert now.utcoffset() == timedelta(0)
    assert abs(now - datetime.now(UTC)) < timedelta(seconds=5)


def test_fake_clock_moves_only_when_told():
    start = datetime(2026, 12, 18, 9, 0, tzinfo=UTC)
    clock = FakeClock(start)
    assert clock.now() == start
    clock.advance(timedelta(hours=2))
    assert clock.now() == start + timedelta(hours=2)


def test_fake_embedder_is_stable_and_shaped_like_bge():
    e = FakeEmbedder()
    assert e.dim == 384
    assert e.model_name == "fake-embedder"
    v = e.embed_query("What is the late fee?")
    assert v.shape == (384,)
    assert v.dtype == np.float32
    assert np.isclose(np.linalg.norm(v), 1.0)
    assert np.array_equal(v, e.embed_query("What is the late fee?"))
    assert np.array_equal(v, e.embed_query("what is THE late fee"))


def test_fake_embedder_puts_shared_words_closer():
    e = FakeEmbedder()
    q = e.embed_query("exam late fee amount")
    near, far = e.embed_passages(["The late fee for the exam is Rs 500.", "Canteen menu today."])
    assert cosine(q, near) > cosine(q, far)


def test_fake_answer_model_streams_scripted_replies_and_counts_calls():
    model = FakeAnswerModel(["The late fee is Rs 500.\nSource: 1", "NOT_FOUND"])
    calls: list[str] = []
    chunks = list(model.stream("system text", "user text", calls))
    assert "".join(chunks) == "The late fee is Rs 500.\nSource: 1"
    assert len(chunks) > 1
    assert all(len(c) <= 8 for c in chunks)
    assert calls == ["fake"]
    assert model.calls == [{"system": "system text", "user": "user text"}]
    assert "".join(model.stream("s", "u", calls)) == "NOT_FOUND"
    assert calls == ["fake", "fake"]


def test_fake_answer_model_raises_a_scripted_error():
    model = FakeAnswerModel([ModelError("down")])
    with pytest.raises(ModelError):
        list(model.stream("s", "u", []))


def test_fake_answer_model_refuses_an_unplanned_call():
    model = FakeAnswerModel([])
    with pytest.raises(AssertionError):
        list(model.stream("s", "u", []))


def sse(*deltas):
    lines = []
    for delta in deltas:
        chunk = {
            "id": "c1",
            "object": "chat.completion.chunk",
            "created": 0,
            "model": "m",
            "choices": [{"index": 0, "delta": delta, "finish_reason": None}],
        }
        lines.append("data: " + httpx.Response(200, json=chunk).text + "\n\n")
    lines.append("data: [DONE]\n\n")
    return "".join(lines).encode()


def nvidia(handler):
    return NvidiaAnswerModel(
        api_key="test-key",
        base_url="https://nvidia.test/v1",
        model="primary-model",
        fallback_model="backup-model",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )


def test_nvidia_model_sends_reasoning_off_and_streams_content_only():
    seen = []

    def handler(request):
        seen.append(request)
        body = sse({"reasoning_content": "thinking"}, {"content": "Rs "}, {"content": "500"})
        return httpx.Response(200, headers={"content-type": "text/event-stream"}, content=body)

    calls: list[str] = []
    text = "".join(nvidia(handler).stream("rules", "question", calls))
    assert text == "Rs 500"
    assert calls == ["primary-model"]
    assert len(seen) == 1
    sent = json.loads(seen[0].content)
    assert sent["model"] == "primary-model"
    assert sent["stream"] is True
    assert sent["temperature"] == 0.2
    assert sent["max_tokens"] == 1024
    assert sent["chat_template_kwargs"] == {"enable_thinking": False}
    assert sent["messages"] == [
        {"role": "system", "content": "rules"},
        {"role": "user", "content": "question"},
    ]
    assert seen[0].headers["authorization"] == "Bearer test-key"
    assert str(seen[0].url) == "https://nvidia.test/v1/chat/completions"


def test_nvidia_model_uses_the_backup_once_when_the_first_fails():
    models = []

    def handler(request):
        model = json.loads(request.content)["model"]
        models.append(model)
        if model == "primary-model":
            return httpx.Response(503, json={"error": "busy"})
        body = sse({"content": "NOT_FOUND"})
        return httpx.Response(200, headers={"content-type": "text/event-stream"}, content=body)

    calls: list[str] = []
    assert "".join(nvidia(handler).stream("s", "u", calls)) == "NOT_FOUND"
    assert models == ["primary-model", "backup-model"]
    assert calls == ["primary-model", "backup-model"]


def test_nvidia_model_uses_the_backup_when_the_first_cannot_connect():
    models = []

    def handler(request):
        model = json.loads(request.content)["model"]
        models.append(model)
        if model == "primary-model":
            raise httpx.ConnectError("refused")
        body = sse({"content": "Rs 500"})
        return httpx.Response(200, headers={"content-type": "text/event-stream"}, content=body)

    calls: list[str] = []
    assert "".join(nvidia(handler).stream("s", "u", calls)) == "Rs 500"
    assert models == ["primary-model", "backup-model"]


def test_nvidia_model_gives_up_when_both_fail():
    count = []

    def handler(request):
        count.append(1)
        return httpx.Response(500, json={"error": "down"})

    calls: list[str] = []
    with pytest.raises(ModelError):
        list(nvidia(handler).stream("s", "u", calls))
    assert len(count) == 2
    assert calls == ["primary-model", "backup-model"]


def test_nvidia_model_does_not_switch_after_text_has_started():
    count = []

    def broken_stream():
        yield sse({"content": "Rs "})[: -len(b"data: [DONE]\n\n")]
        raise httpx.ReadError("cut")

    def handler(request):
        count.append(1)
        return httpx.Response(
            200, headers={"content-type": "text/event-stream"}, content=broken_stream()
        )

    calls: list[str] = []
    got = []
    with pytest.raises(ModelError):
        for chunk in nvidia(handler).stream("s", "u", calls):
            got.append(chunk)
    assert got == ["Rs "]
    assert len(count) == 1
    assert calls == ["primary-model"]


@pytest.mark.model
def test_real_embedder_ranks_the_right_passage_first(settings):
    e = build_parts(settings, fake=False).embedder
    q = e.embed_query("What is the late fee for exam registration?")
    assert q.shape == (384,)
    assert np.isclose(np.linalg.norm(q), 1.0, atol=1e-3)
    near, far = e.embed_passages(
        [
            "Students who register after the last date must pay a late fee of Rs 500.",
            "The college canteen serves lunch from 12.30 pm to 2 pm.",
        ]
    )
    assert cosine(q, near) > cosine(q, far) + 0.1

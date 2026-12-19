import json
from datetime import UTC, datetime, timedelta

import httpx
import numpy as np
import pytest

from app.adapters.answer_model import NvidiaAnswerModel
from app.adapters.clock import SystemClock
from app.adapters.embedder import FastEmbedEmbedder
from app.adapters.fakes import FakeAnswerModel, FakeClock, FakeEmbedder
from app.adapters.ports import ModelCall, ModelError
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


def test_fake_answer_model_gives_scripted_replies_and_counts_calls():
    model = FakeAnswerModel(["first reply", "second reply"])
    calls: list[ModelCall] = []
    assert model.reply("system text", "user text", {"type": "object"}, calls) == "first reply"
    assert [(c.model, c.error) for c in calls] == [("fake", None)]
    assert model.calls == [
        {"system": "system text", "user": "user text", "schema": {"type": "object"}}
    ]
    assert model.reply("s", "u", {}, calls) == "second reply"
    assert len(calls) == 2


def test_fake_answer_model_raises_a_scripted_error_and_counts_it():
    calls: list[ModelCall] = []
    with pytest.raises(ModelError):
        FakeAnswerModel([ModelError("down")]).reply("s", "u", {}, calls)
    assert [(c.model, c.error) for c in calls] == [("fake", "ModelError")]


def test_fake_answer_model_refuses_an_unplanned_call():
    with pytest.raises(AssertionError):
        FakeAnswerModel([]).reply("s", "u", {}, [])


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


def streamed(*deltas):
    return httpx.Response(200, headers={"content-type": "text/event-stream"}, content=sse(*deltas))


SCHEMA = {"type": "object", "properties": {"found": {"const": True}}}


def test_nvidia_model_forces_the_format_and_returns_the_whole_reply():
    seen = []

    def handler(request):
        seen.append(request)
        return streamed(
            {"role": "assistant", "content": ""},
            {"reasoning_content": "thinking"},
            {"content": '{"found"'},
            {"content": ": true}"},
        )

    calls: list[ModelCall] = []
    assert nvidia(handler).reply("rules", "question", SCHEMA, calls) == '{"found": true}'
    (call,) = calls
    assert (call.model, call.error) == ("primary-model", None)
    assert 0 <= call.first_word_ms <= call.total_ms
    assert len(seen) == 1
    sent = json.loads(seen[0].content)
    assert sent["model"] == "primary-model"
    assert sent["stream"] is True
    assert sent["temperature"] == 0.2
    assert sent["max_tokens"] == 1024
    assert sent["chat_template_kwargs"] == {"enable_thinking": False}
    assert sent["response_format"] == {
        "type": "json_schema",
        "json_schema": {"name": "reply", "strict": True, "schema": SCHEMA},
    }
    assert sent["messages"] == [
        {"role": "system", "content": "rules"},
        {"role": "user", "content": "question"},
    ]
    assert seen[0].headers["authorization"] == "Bearer test-key"
    assert str(seen[0].url) == "https://nvidia.test/v1/chat/completions"


def test_the_main_model_gets_four_silent_seconds_and_the_backup_twenty():
    waits = {}

    def handler(request):
        model = json.loads(request.content)["model"]
        waits[model] = request.extensions["timeout"]
        if model == "primary-model":
            raise httpx.ReadTimeout("silent", request=request)
        return streamed({"content": "{}"})

    calls: list[ModelCall] = []
    assert nvidia(handler).reply("s", "u", SCHEMA, calls) == "{}"
    assert (waits["primary-model"]["read"], waits["primary-model"]["connect"]) == (4.0, 4.0)
    assert waits["backup-model"]["read"] == 20.0
    main, backup = calls
    assert (main.model, main.first_word_ms, main.error) == (
        "primary-model",
        None,
        "APITimeoutError",
    )
    assert (backup.model, backup.error) == ("backup-model", None)


def test_both_models_get_the_same_question_and_format():
    bodies = []

    def handler(request):
        bodies.append(json.loads(request.content))
        if len(bodies) == 1:
            return httpx.Response(503, json={"error": "secret detail"})
        return streamed({"content": "{}"})

    calls: list[ModelCall] = []
    nvidia(handler).reply("rules", "question", SCHEMA, calls)
    assert [body.pop("model") for body in bodies] == ["primary-model", "backup-model"]
    assert bodies[0] == bodies[1]
    assert calls[0].error == "InternalServerError 503"
    assert calls[0].first_word_ms is None


def test_nvidia_model_uses_the_backup_when_the_first_cannot_connect():
    def handler(request):
        if json.loads(request.content)["model"] == "primary-model":
            raise httpx.ConnectError("refused")
        return streamed({"content": "{}"})

    calls: list[ModelCall] = []
    assert nvidia(handler).reply("s", "u", SCHEMA, calls) == "{}"
    assert [(c.model, c.error) for c in calls] == [
        ("primary-model", "APIConnectionError"),
        ("backup-model", None),
    ]


def test_nvidia_model_gives_up_when_both_fail():
    count = []

    def handler(request):
        count.append(1)
        return httpx.Response(500, json={"error": "down"})

    calls: list[ModelCall] = []
    with pytest.raises(ModelError):
        nvidia(handler).reply("s", "u", SCHEMA, calls)
    assert len(count) == 2
    assert [c.error for c in calls] == ["InternalServerError 500"] * 2


def test_a_reply_that_breaks_off_is_dropped_and_the_backup_asked():
    def broken_stream():
        yield sse({"content": '{"found": '})[: -len(b"data: [DONE]\n\n")]
        raise httpx.ReadTimeout("silent")

    def handler(request):
        if json.loads(request.content)["model"] == "primary-model":
            return httpx.Response(
                200, headers={"content-type": "text/event-stream"}, content=broken_stream()
            )
        return streamed({"content": '{"found": true}'})

    calls: list[ModelCall] = []
    assert nvidia(handler).reply("s", "u", SCHEMA, calls) == '{"found": true}'
    main, backup = calls
    assert main.error
    assert "silent" not in main.error
    assert isinstance(main.first_word_ms, int)
    assert backup.error is None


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

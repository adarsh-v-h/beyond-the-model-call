import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

from fastapi.testclient import TestClient
from test_ask import SEM5, seed
from test_ask_api import ask, events

from app.adapters.ports import ModelCall
from app.config import load_config
from app.main import create_app
from app.parts import build_parts
from tests.replies import found

STUDENTS = 60


class SlowModel:
    def __init__(self, text):
        self.text = text
        self.lock = threading.Lock()
        self.count = 0
        self.release = threading.Event()

    def reply(self, system, user, schema, calls):
        calls.append(ModelCall("slow", 1, 1, None))
        with self.lock:
            self.count += 1
        self.release.wait(10)
        return self.text


def make_client(settings, pool, model):
    parts = replace(build_parts(settings, fake=True), answer_model=model)
    config = load_config().model_copy(update={"retrieve_min": 0.55, "flight_wait_seconds": 4})
    return TestClient(create_app(parts=parts, pool=pool, config=config))


def wait_until(check, seconds):
    end = time.monotonic() + seconds
    while not check() and time.monotonic() < end:
        time.sleep(0.02)
    return check()


def test_sixty_students_with_one_new_question_all_get_the_answer(settings, pool):
    seed(pool, "bandersnatch exam hall seating plan", SEM5)
    model = SlowModel(found("Seats are on the notice board.", 1))
    with make_client(settings, pool, model) as client, ThreadPoolExecutor(STUDENTS) as workers:
        waiting = [
            workers.submit(ask, client, "bandersnatch exam hall seating plan")
            for _ in range(STUDENTS)
        ]
        assert wait_until(lambda: model.count == 1, 5)
        time.sleep(1)
        model.release.set()
        replies = [events(job.result(30))[-1] for job in waiting]
    assert [name for name, _ in replies] == ["done"] * STUDENTS
    assert {data["answer"] for _, data in replies} == {"Seats are on the notice board."}
    assert model.count == 1


def test_a_saved_answer_is_quick_while_sixty_new_questions_wait(settings, pool):
    seed(pool, "frumious lab record deadline", SEM5)
    model = SlowModel(found("Submit it by Friday.", 1))
    model.release.set()
    with make_client(settings, pool, model) as client, ThreadPoolExecutor(STUDENTS) as workers:
        assert events(ask(client, "frumious lab record deadline"))[-1][1]["path"] == "new"
        model.release.clear()
        waiting = [
            workers.submit(ask, client, f"frumious lab record deadline {word}")
            for word in (f"group{number}" for number in range(STUDENTS))
        ]
        assert wait_until(lambda: model.count == STUDENTS + 1, 5)
        start = time.monotonic()
        saved = events(ask(client, "frumious lab record deadline"))[-1]
        took = time.monotonic() - start
        model.release.set()
        replies = [events(job.result(30))[-1] for job in waiting]
    assert (saved[0], saved[1]["path"]) == ("done", "exact")
    assert took < 1
    assert [name for name, _ in replies] == ["done"] * STUDENTS

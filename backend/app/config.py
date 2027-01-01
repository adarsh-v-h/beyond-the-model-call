from datetime import timedelta, timezone
from pathlib import Path

import yaml
from pydantic import BaseModel, Field

DEFAULT_PATH = Path(__file__).resolve().parents[1] / "config.yaml"
INDIA = timezone(timedelta(hours=5, minutes=30))


class Config(BaseModel):
    schemes: list[str] = Field(min_length=1)
    semesters: list[int] = Field(min_length=1)
    similar_question_min: float = Field(ge=0, le=1)
    match_min: float = Field(ge=0, le=1)
    retrieve_min: float = Field(ge=0, le=1)
    answered_min: float = Field(ge=0, le=1)
    cache_size: int = Field(ge=1)
    report_limit: int = Field(ge=1)
    top_k: int = Field(ge=1)
    word_k: int = Field(ge=0)
    word_match_min: float = Field(ge=0, le=1)
    flight_wait_seconds: float = Field(gt=0)
    ask_slots: int = Field(ge=1)
    exam_words: list[str] = Field(min_length=1)
    closing_min: float = Field(ge=0, le=1)
    closing_emoji: list[str] = Field(min_length=1)


def load_config(path: Path = DEFAULT_PATH) -> Config:
    return Config.model_validate(yaml.safe_load(path.read_text()))

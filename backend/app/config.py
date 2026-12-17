from pathlib import Path

import yaml
from pydantic import BaseModel, Field

DEFAULT_PATH = Path(__file__).resolve().parents[1] / "config.yaml"


class Config(BaseModel):
    schemes: list[str] = Field(min_length=1)
    semesters: list[int] = Field(min_length=1)
    similar_question_min: float = Field(default=0.75, ge=0, le=1)
    match_min: float = Field(default=0.75, ge=0, le=1)


def load_config(path: Path = DEFAULT_PATH) -> Config:
    return Config.model_validate(yaml.safe_load(path.read_text()))

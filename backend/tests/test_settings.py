import pytest
from pydantic import ValidationError

from app.config import Config, load_config
from app.settings import PROJECT_DIR, Settings

FIELDS = {
    "nvidia_api_key": "k",
    "nvidia_base_url": "https://integrate.api.nvidia.com/v1",
    "nvidia_model": "nvidia/nemotron-3-ultra-550b-a55b",
    "nvidia_fallback_model": "nvidia/nemotron-3.5-super-vl-120b-a12b",
    "embedding_model": "BAAI/bge-small-en-v1.5",
    "db_host": "127.0.0.1",
    "db_port": 5432,
    "db_name": "exam_faq",
    "db_test_name": "exam_faq_test",
    "db_user": "exam_faq",
    "db_password": "secret-pass-123",
    "backend_host": "127.0.0.1",
    "backend_port": 8000,
}


@pytest.fixture
def clean_env(monkeypatch):
    for name in FIELDS:
        monkeypatch.delenv(name.upper(), raising=False)


def test_settings_load_from_project_env_file(settings):
    assert settings.db_test_name != settings.db_name
    assert settings.nvidia_model.startswith("nvidia/")
    assert settings.nvidia_fallback_model.startswith("nvidia/")
    assert settings.nvidia_model != settings.nvidia_fallback_model
    assert isinstance(settings.db_port, int)


def test_settings_accept_every_field(clean_env):
    s = Settings(_env_file=None, **FIELDS)
    assert s.db_name == "exam_faq"
    assert s.backend_port == 8000


@pytest.mark.parametrize("missing", ["db_password", "db_test_name", "nvidia_model"])
def test_settings_refuse_a_missing_value(clean_env, missing):
    values = {k: v for k, v in FIELDS.items() if k != missing}
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **values)


def test_the_sample_env_file_names_every_setting():
    lines = (PROJECT_DIR / ".env.example").read_text().splitlines()
    sample = dict(line.split("=", 1) for line in lines if "=" in line and not line.startswith("#"))
    assert {name.upper() for name in Settings.model_fields} <= set(sample)
    assert sample["NVIDIA_MODEL"] and sample["NVIDIA_FALLBACK_MODEL"]
    assert sample["NVIDIA_MODEL"] != sample["NVIDIA_FALLBACK_MODEL"]
    assert sample["NVIDIA_API_KEY"] == sample["DB_PASSWORD"] == ""


def test_secrets_do_not_show_when_printed(clean_env):
    s = Settings(_env_file=None, **FIELDS)
    shown = repr(s) + str(s) + str(s.model_dump())
    assert "secret-pass-123" not in shown
    assert "nvidia_api_key='k'" not in shown
    assert s.db_password.get_secret_value() == "secret-pass-123"
    assert s.nvidia_api_key.get_secret_value() == "k"


def test_default_config_lists_the_profile_choices():
    config = load_config()
    assert config.schemes == ["2021", "2022", "2025"]
    assert config.semesters == [1, 2, 3, 4, 5, 6, 7, 8]


def test_config_refuses_an_empty_scheme_list():
    values = load_config().model_dump()
    assert Config(**values) == load_config()
    with pytest.raises(ValidationError):
        Config(**{**values, "schemes": []})


def test_every_config_value_comes_from_the_file():
    assert all(field.is_required() for field in Config.model_fields.values())


def test_the_words_that_name_exams_are_whole_lower_case_and_never_empty():
    words = load_config().exam_words
    assert {"exam", "examination", "hall ticket", "revaluation", "backlogs", "cgpa"} <= set(words)
    assert all(word == word.lower().strip() for word in words)
    with pytest.raises(ValidationError):
        Config(**{**load_config().model_dump(), "exam_words": []})

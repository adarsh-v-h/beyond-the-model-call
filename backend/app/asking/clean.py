import json
import re
import unicodedata
from pathlib import Path

GLOSSARY: dict[str, str] = json.loads(
    (Path(__file__).resolve().parents[2] / "glossary.json").read_text()
)
_TERMS = re.compile(
    r"\b(" + "|".join(re.escape(key) for key in sorted(GLOSSARY, key=len, reverse=True)) + r")\b"
)


def clean(text: str) -> str:
    text = " ".join(unicodedata.normalize("NFKC", text).lower().split()).rstrip("?.! ")
    return _TERMS.sub(lambda match: GLOSSARY[match.group(1)], text)

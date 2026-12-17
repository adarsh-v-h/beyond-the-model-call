from pathlib import Path


def check_key(key: str) -> str:
    if key.startswith("/") or ".." in Path(key).parts:
        raise ValueError("bad file key")
    return key


class LocalFileStore:
    def __init__(self, root: Path) -> None:
        self._root = root

    def save(self, key: str, data: bytes) -> None:
        path = self._root / check_key(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def load(self, key: str) -> bytes:
        path = self._root / check_key(key)
        if not path.is_file():
            raise KeyError(key)
        return path.read_bytes()

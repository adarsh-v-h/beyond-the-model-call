from pathlib import Path

from app.adapters.ports import check_key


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

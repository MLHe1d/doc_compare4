"""Заглушка — реализуйте при необходимости."""
from pathlib import Path
def read_xlsb(path: Path) -> dict:
    raise NotImplementedError(f"Ридер для {path.suffix} не реализован в этой версии.")

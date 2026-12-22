import json
import tomllib
from dataclasses import dataclass
from pathlib import Path

from dirhash import dirhash

ROOT = Path(__file__).resolve().parents[2]
KIT = ROOT / "kit"


@dataclass(frozen=True)
class Task:
    split: str
    name: str
    checksum: str

    @property
    def path(self):
        return KIT / "tasks" / self.split / self.name

    @property
    def instruction(self):
        file = self.path / "instruction.md"
        return file.read_text(encoding="utf-8") if file.is_file() else ""

    def describe(self):
        try:
            text = self.instruction
        except (UnicodeError, OSError):
            text = ""
        mode = ("GUI" if "gui.local" in text else "X11" if "DISPLAY=:99" in text
                else "Web" if "http://" in text else "File")
        return dict(name=self.name, split=self.split, mode=mode, instruction=text)


def catalog():
    sums = json.loads((KIT / "CHECKSUMS.json").read_text(encoding="utf-8"))
    return {name: Task(split, name, checksum)
            for split in ("examples", "public") for name, checksum in sums[split].items()}


def structure(task):
    if not task.instruction.strip():
        raise ValueError("Thiếu đề bài")
    if not (task.path / "environment/Dockerfile").is_file():
        raise ValueError("Thiếu Dockerfile")
    if task.split == "examples" and not (task.path / "tests/test.sh").is_file():
        raise ValueError("Thiếu bộ chấm mẫu")


def config(task):
    data = tomllib.loads((task.path / "task.toml").read_text(encoding="utf-8"))
    if data["task"]["name"].split("/")[-1] != task.name or data["agent"]["timeout_sec"] != 600:
        raise ValueError("Sai tên hoặc thời gian chạy")


def integrity(task):
    if dirhash(task.path, "sha256") != task.checksum:
        raise ValueError("Checksum khác bản phát hành")


CHECKS = {"Cấu trúc": structure, "Cấu hình": config, "Checksum": integrity}


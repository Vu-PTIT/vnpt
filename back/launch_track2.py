"""Executed in WSL from kit/. Keep the Linux paths in Harbor job configs."""
import os
from pathlib import Path
import sys

bin_dir = Path.home() / ".venvs/vnpt-track2/bin"
os.environ["PATH"] = str(bin_dir) + os.pathsep + os.environ["PATH"]
os.environ["PYTHONPATH"] = str(Path(__file__).resolve().parent)
os.environ["PYTHONUNBUFFERED"] = "1"
os.execv(bin_dir / "track2", ["track2", *sys.argv[1:]])


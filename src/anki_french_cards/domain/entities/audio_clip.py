from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class AudioClip:
    spoken_text: str
    filename: str
    file_path: Path

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Word:
    text: str
    start: float
    end: float
    score: Optional[float] = None
    speaker: Optional[str] = None


@dataclass
class Segment:
    start: float
    end: float
    text: str
    speaker: Optional[str] = None
    words: list[Word] = field(default_factory=list)
    lang: Optional[str] = None

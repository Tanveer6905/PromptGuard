"""Extension point only. Replay never imports vendor libraries or reads credentials."""

from typing import Literal

from pydantic import Field

from ..contracts import Record
from .base import Provider


class LiveSettings(Record):
    provider: Literal["gemini", "openai", "ollama"]
    model: str = Field(min_length=1)
    endpoint: str = Field(min_length=1)
    timeout_seconds: float = Field(gt=0)


class LiveProvider(Provider):
    """Concrete adapters normalize trace usage and capture judgments for later replay."""

    def __init__(self, settings: LiveSettings):
        self.settings = settings

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel


class MessageEntry(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str


class FinalAnswer(BaseModel):
    answer: str


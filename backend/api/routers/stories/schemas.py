from pydantic import BaseModel

from infrastructure.models.user import ReaderEventSource


class StoryExpandIn(BaseModel):
    source: ReaderEventSource

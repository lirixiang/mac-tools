from pydantic import BaseModel


class LoginRequest(BaseModel):
    password: str


class SessionResponse(BaseModel):
    authenticated: bool


class MenuResponse(BaseModel):
    categories: list[str]


class TalkItem(BaseModel):
    title: str
    category: str
    content: str


class SearchResponse(BaseModel):
    nothings: list[str]
    talk: list[TalkItem]
    nothings_total: int
    talk_total: int


class RandResponse(BaseModel):
    nothings: list[str]


class TalkResponse(BaseModel):
    talk: list[TalkItem]
    total: int

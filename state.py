"""LangGraph state: built-in message reducer + custom research-history reducer."""
from typing import Annotated, TypedDict, NotRequired
from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages

def append_unique(existing: list[str], new: list[str]) -> list[str]:
    return list(dict.fromkeys((existing or []) + (new or [])))

class State(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]
    user_id: str
    search_results: Annotated[list[str], append_unique]
    database_enabled: NotRequired[bool]

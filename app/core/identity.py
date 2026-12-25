"""Who the current tool call is for, so tools can keep per-user data apart."""
from contextvars import ContextVar

# None means the local stdio client: a trusted, single-user process with no login.
current_user_id: ContextVar[str | None] = ContextVar("current_user_id", default=None)

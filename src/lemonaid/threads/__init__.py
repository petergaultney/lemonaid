"""The threads a user and a lemon keep in the lemon's brief.

`record` is what a thread is, `reading` and `editing` are its text in the brief, `user` and `cli` are
what each side does, `chat` saves a chat message as one, and `holds` keeps a lemon's turn from
ending while it owes a reply. The terminal brief view, the stand and the hooks call these.
"""

from . import chat, editing, holds, reading, record, user

__all__ = ["chat", "editing", "holds", "reading", "record", "user"]

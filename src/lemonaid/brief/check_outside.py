"""`outside` must say who the lemon waits on."""

from . import now, status

PROBLEM = (
    "Status `outside` needs a first bullet under `### Waiting on` that names who has the next move,"
    " written `Name: what they owe`, as `Caleb: changes on #674`; a name is at most four words"
    " and a colon inside a link doesn't count"
)


def problems(text: str) -> list[str]:
    parts = status.split(text)
    if parts.status != "outside" or now.outside_party(now.parse(parts.now).waiting_on):
        return []

    return [PROBLEM]

import threading
import time

from lemonaid.messages import store
from lemonaid.watch import batch_wait, delivery


def eventually(predicate):
    deadline = time.monotonic() + 5
    while not predicate():
        assert time.monotonic() < deadline
        time.sleep(0.01)


def start(
    tmp_path,
    text,
    deliver,
    notes=None,
    quiet=0.05,
    latest_turn=None,
    writer="",
    edits_by_turn=False,
    queued=False,
):
    path = tmp_path / "brief.md"
    path.write_text(text)
    mailbox = store.mailbox_for_id("task.IndexElf")
    mailbox.mkdir(parents=True, exist_ok=True)
    root = tmp_path / "cursors"
    stop = threading.Event()
    errors = []

    def run():
        try:
            batch_wait.wait(
                path,
                mailbox,
                root,
                writer,
                deliver,
                lambda: not stop.is_set(),
                cwd=tmp_path,
                interval=0.01,
                quiet=quiet,
                notes=lambda: notes or {},
                latest_turn=latest_turn,
                edits_by_turn=edits_by_turn,
                queued=queued,
            )
        except delivery.Failed as error:
            errors.append(error)

    thread = threading.Thread(target=run)
    thread.start()
    return path, mailbox, root, stop, thread, errors


BRIEF = "# task\n\nBrief-ID: task.IndexElf\n\n## Watching\n"

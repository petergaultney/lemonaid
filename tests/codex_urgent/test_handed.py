from lemonaid.messages import steered

from .shared import THREAD, urgent_message


def test_a_record_settled_while_it_is_looked_up_still_counts_as_handed(monkeypatch):
    message = urgent_message()
    record = steered.Unsettled(
        THREAD, "unix://", "turn-2", "c", "text", (message,), steered.State.ACCEPTED
    )
    steered.hold(record)
    holding = steered.holding

    def settled_meanwhile(found):
        steered.release(record)  # the service settles it after the caller began checking
        return holding(found)

    monkeypatch.setattr(steered, "holding", settled_meanwhile)

    assert steered.handed(message)


def test_a_withdrawn_steer_leaves_its_message_unhanded():
    message = urgent_message()
    record = steered.Unsettled(
        THREAD, "unix://", "turn-2", "c", "text", (message,), steered.State.SENT
    )
    steered.hold(record)
    steered.withdraw(record)

    assert not steered.handed(message)

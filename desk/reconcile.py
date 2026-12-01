from desk.receipts import read_confirmation, save_confirmation
from desk.requests import mark_confirmed, mark_pending, read_request, register_request
from floor.link import LinkUnavailable
from storage import write


def apply_outcome(db, request, outcome):
    if outcome is None or outcome.identity() != request.identity():
        return None
    receipt = save_confirmation(db, outcome)
    mark_confirmed(db, request)
    return receipt


def _check_with_floor(db, request, exchange):
    try:
        outcome = exchange(request)
    except LinkUnavailable:
        outcome = None
    with write(db):
        # Another lookup may have confirmed the request while the link was in use.
        receipt = read_confirmation(db, request.scene, request.request)
        if receipt is None:
            receipt = apply_outcome(db, request, outcome)
        if receipt is None:
            mark_pending(db, request)
            return 202, {**request.identity(), 'state': 'pending'}
        return receipt.response()


def command(db, link, scene, request, action, occurrence):
    with write(db):
        original = register_request(db, scene, request, action, occurrence)
        receipt = read_confirmation(db, scene, request)
    if receipt is not None:
        return receipt.response()
    return _check_with_floor(db, original, link.deliver)


def order(db, link, scene, request):
    original = read_request(db, scene, request)
    receipt = read_confirmation(db, scene, request)
    if receipt is not None:
        return receipt.response()
    return _check_with_floor(db, original, link.lookup)

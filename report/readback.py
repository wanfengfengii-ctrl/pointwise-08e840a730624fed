from report.book import find_signed_book
from storage import Problem


def book(db, handoff):
    signed = find_signed_book(db, handoff)
    if signed is None:
        raise Problem(404, 'unknown handoff')
    return signed.response()

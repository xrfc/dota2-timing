"""The second practice catalog has its own schedule, inputs and ticket store."""

from .decision_match import MatchBook
from .decision_transfer_cases import TransferSource, schedule


class TransferBook(MatchBook):
    _registered = staticmethod(schedule)

    def __init__(self, source=None):
        super().__init__(TransferSource() if source is None else source)

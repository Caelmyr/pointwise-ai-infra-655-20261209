"""Produce handover quotes from the readings visible at issue time."""
from .tickets import Handover, QuoteResult, TicketBook
from ..telemetry import EvidenceStatus


class ShiftDesk:
    def __init__(self, evidence, book=None):
        self._evidence = evidence
        self._book = TicketBook() if book is None else book

    def quote(self, shift, station, start, end):
        evidence = self._evidence.inspect(station, start, end)
        if evidence.status is not EvidenceStatus.AGREED or evidence.tips is None:
            # Both "no complete reading" and "contradictory complete readings"
            # leave no confirmable row; a new quote replaces any pending one.
            self._book.remove(shift)
            return QuoteResult(shift, evidence.status.value, None)
        row = Handover(shift, station, start, end, evidence.tips, evidence.packets)
        revision = self._evidence.station_revision(station)
        self._book.put(row, revision)
        return QuoteResult(shift, evidence.status.value, row)

    def ticket(self, shift):
        return self._book.get(shift)

    def abandon(self, shift):
        return self._book.remove(shift)

    def verify(self, ticket):
        # Existing tickets are confirmed from the individual records they cite
        # together with the complete evidence currently visible.  Readbacks
        # that arrived after the quote may add equivalent chains; a complete
        # disagreement invalidates the old quote.
        row = ticket.row
        verify_row = getattr(self._evidence, 'verify_row', None)
        if verify_row is not None:
            return bool(verify_row(row))
        evidence = self._evidence.inspect(row.station, row.start, row.end)
        return evidence.status is EvidenceStatus.AGREED and evidence.tips == row.tips

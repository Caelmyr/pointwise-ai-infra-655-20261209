"""Produce handover quotes from the readings visible at issue time."""
from .tickets import Handover, QuoteResult, TicketBook


class ShiftDesk:
    def __init__(self, evidence, book=None):
        self._evidence = evidence
        self._book = TicketBook() if book is None else book

    def quote(self, shift, station, start, end):
        evidence = self._evidence.inspect(station, start, end)
        if evidence.tips is None:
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
        # Existing tickets can be confirmed from the individual records they cite.
        row = ticket.row
        evidence = self._evidence.inspect(row.station, row.start, row.end)
        return evidence.tips == row.tips and evidence.packets == row.packets

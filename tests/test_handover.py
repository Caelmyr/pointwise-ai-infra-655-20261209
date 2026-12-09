from types import SimpleNamespace
import unittest

from rainledger.handover import Handover, ShiftDesk, TicketBook, audit_record
from rainledger.telemetry import Coverage, EvidenceStatus


class GaugeStub:
    def __init__(self, coverage, revision=31):
        self.coverage = coverage
        self.revision = revision
        self.queries = []

    def inspect(self, station, start, end):
        self.queries.append((station, start, end))
        return self.coverage

    def station_revision(self, station):
        return self.revision


class TestHandoverTests(unittest.TestCase):
    def test_quote_retains_window_epoch_and_cited_packets(self):
        gauge = GaugeStub(Coverage(EvidenceStatus.AGREED, 14, ('p9',)))
        desk = ShiftDesk(gauge)
        ticket = desk.quote('m', 'ridge', 4, 19)
        self.assertEqual(gauge.queries, [('ridge', 4, 19)])
        self.assertEqual(desk.ticket('m').issued_revision, 31)
        self.assertEqual(ticket.public(), {'quote': 'm', 'row': {'shift': 'm', 'station': 'ridge',
                         'start': 4, 'end': 19, 'tips': 14, 'packets': ['p9']}, 'evidence': 'agreed'})

    def test_incomplete_quote_replaces_prior_same_shift_ticket(self):
        gauge = GaugeStub(Coverage(EvidenceStatus.AGREED, 1, ('p',)))
        desk = ShiftDesk(gauge)
        desk.quote('A', 'ridge', 2, 3)
        self.assertIsNotNone(desk.ticket('A'))
        gauge.coverage = Coverage(EvidenceStatus.INCOMPLETE)
        result = desk.quote('A', 'ridge', 0, 3)
        self.assertEqual(result.public(), {'quote': 'A', 'row': None, 'evidence': 'incomplete'})
        self.assertIsNone(desk.ticket('A'))

    def test_abandon_only_discards_requested_shift(self):
        gauge = GaugeStub(Coverage(EvidenceStatus.AGREED, 0, ('quiet',)))
        desk = ShiftDesk(gauge)
        desk.quote('A', 'ridge', 2, 3)
        desk.quote('B', 'ridge', 2, 3)
        self.assertEqual(desk.abandon('B').row.shift, 'B')
        self.assertIsNone(desk.ticket('B'))
        self.assertEqual(desk.ticket('A').row.tips, 0)
        self.assertIsNone(desk.abandon('B'))

    def test_book_replacement_preserves_previous_receipt_as_a_value(self):
        book = TicketBook()
        old = Handover('shift', 'ridge', 2, 3, 0, ('p',))
        new = Handover('shift', 'ridge', 2, 3, 2, ('q',))
        old_ticket = book.put(old, 4)
        new_ticket = book.put(new, 5)
        self.assertEqual(old_ticket.row.tips, 0)
        self.assertEqual(book.get('shift'), new_ticket)
        self.assertEqual(new_ticket.issued_revision, 5)

    def test_audit_reads_only_the_named_station_packets(self):
        row = Handover('e', 'crest', 0, 4, 3, ('l', 'r'))
        packets = {('crest','l'): SimpleNamespace(start=0, end=2, tips=1),
                   ('crest','r'): SimpleNamespace(start=2, end=4, tips=2),
                   ('next','l'): SimpleNamespace(start=0, end=2, tips=5)}
        receipt = audit_record('e', row, lambda station, key: packets.get((station, key)))
        self.assertEqual(receipt.outcome, 'verified')
        self.assertEqual(sum(item.tips for item in receipt.readings), 3)
        self.assertEqual(receipt.public()['readings'][0]['id'], 'l')

    def test_audit_distinguishes_missing_packet_and_different_amount(self):
        row = Handover('e', 'crest', 0, 4, 3, ('l',))
        self.assertEqual(audit_record('e', row, lambda *_: None).outcome, 'reading_unavailable')
        seen = SimpleNamespace(start=0, end=4, tips=4)
        self.assertEqual(audit_record('e', row, lambda *_: seen).outcome, 'amount_mismatch')
        self.assertEqual(audit_record('e', None, lambda *_: self.fail('unexpected lookup')).outcome, 'not_posted')

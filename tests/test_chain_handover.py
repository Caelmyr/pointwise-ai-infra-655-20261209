"""Regression tests for contiguous-chain evidence, order independence and
station minute ownership (the gsb_solo_655 family of handover traps)."""
import io
import json
import unittest

from rainledger.archive import Archive
from rainledger.handover import ShiftDesk
from rainledger.telemetry import Coverage, CoverageService, EvidenceStatus, ObservationStore, Packet
from rainledger.__main__ import serve


def encode(commands):
    return ''.join(json.dumps(command, ensure_ascii=False) + '\n' for command in commands).encode()


def send(commands, block=65536):
    output = io.StringIO()
    serve(io.BytesIO(encode(commands)), output, block)
    return [json.loads(line) for line in output.getvalue().splitlines()]


def packet(station, identifier, start, end, tips):
    return {'op': 'packet', 'station': station, 'id': identifier,
            'start': start, 'end': end, 'tips': tips}


def quote(station, shift, start, end):
    return {'op': 'quote', 'station': station, 'shift': shift,
            'start': start, 'end': end}


class ChainEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.store = ObservationStore()
        self.service = CoverageService(self.store)

    def add(self, *rows):
        for row in rows:
            self.store.add(row)

    def test_three_contiguous_two_minute_readings_certify_six_minutes(self):
        # The load shape: three touching 2-minute readbacks plus a same-value
        # 4-minute prefix.  The quote must confirm the sum from the chain and
        # cite the finest complete chain.
        self.add(Packet('g', 'a', 0, 2, 1), Packet('g', 'b', 2, 4, 2),
                 Packet('g', 'c', 4, 6, 3), Packet('g', 'pre', 0, 4, 3))
        coverage = self.service.inspect('g', 0, 6)
        self.assertEqual(coverage, Coverage(EvidenceStatus.AGREED, 6, ('a', 'b', 'c')))

    def test_all_equivalent_decompositions_must_agree(self):
        self.add(Packet('g', 'a', 0, 2, 1), Packet('g', 'b', 2, 4, 2),
                 Packet('g', 'c', 4, 6, 3), Packet('g', 'pre', 0, 4, 3),
                 Packet('g', 'post', 2, 6, 5))
        self.assertEqual(self.service.inspect('g', 0, 6),
                         Coverage(EvidenceStatus.AGREED, 6, ('a', 'b', 'c')))

    def test_gap_is_incomplete_and_nothing_is_apportioned(self):
        self.add(Packet('g', 'a', 0, 2, 1), Packet('g', 'b', 4, 6, 2))
        self.assertEqual(self.service.inspect('g', 0, 6).status, EvidenceStatus.INCOMPLETE)

    def test_contradicting_complete_readings_are_disputed(self):
        self.add(Packet('g', 'primary', 0, 6, 7), Packet('g', 'backup', 0, 6, 8))
        coverage = self.service.inspect('g', 0, 6)
        self.assertEqual(coverage.status, EvidenceStatus.DISPUTED)
        self.assertIsNone(coverage.tips)
        self.assertEqual(coverage.packets, ())

    def test_agreeing_primary_backup_are_order_independent(self):
        first = ObservationStore()
        second = ObservationStore()
        rows = [Packet('g', 'primary', 0, 6, 4), Packet('g', 'backup', 0, 6, 4)]
        for row in rows:
            first.add(row)
        for row in reversed(rows):
            second.add(row)
        a = CoverageService(first).inspect('g', 0, 6)
        b = CoverageService(second).inspect('g', 0, 6)
        self.assertEqual(a, b)
        self.assertEqual(a, Coverage(EvidenceStatus.AGREED, 4, ('backup',)))

    def test_chain_resolution_is_a_pure_function_of_packet_set(self):
        import itertools
        rows = [Packet('g', 'a', 0, 2, 1), Packet('g', 'b', 2, 4, 2),
                Packet('g', 'c', 4, 6, 3), Packet('g', 'pre', 0, 4, 3),
                Packet('g', 'post', 2, 6, 5)]
        expected = None
        for perm in itertools.permutations(rows):
            store = ObservationStore()
            for row in perm:
                store.add(row)
            coverage = CoverageService(store).inspect('g', 0, 6)
            if expected is None:
                expected = coverage
            self.assertEqual(coverage, expected)
        self.assertEqual(expected.packets, ('a', 'b', 'c'))

    def test_verify_row_accepts_consistent_late_finer_evidence(self):
        self.add(Packet('g', 'direct', 0, 6, 5))
        desk = ShiftDesk(CoverageService(self.store))
        result = desk.quote('q', 'g', 0, 6)
        self.assertEqual(result.row.packets, ('direct',))
        self.assertTrue(desk.verify(desk.ticket('q')))
        # Consistent new chain arrives after the quote.
        self.add(Packet('g', 'c1', 0, 2, 1), Packet('g', 'c2', 2, 4, 2),
                 Packet('g', 'c3', 4, 6, 2))
        self.assertTrue(desk.verify(desk.ticket('q')))

    def test_verify_row_rejects_complete_disagreement(self):
        self.add(Packet('g', 'a', 0, 6, 3))
        desk = ShiftDesk(CoverageService(self.store))
        desk.quote('q', 'g', 0, 6)
        self.add(Packet('g', 'rival', 0, 6, 9))
        self.assertFalse(desk.verify(desk.ticket('q')))


class ArchiveOwnershipTests(unittest.TestCase):
    def test_overlapping_windows_same_station_rejected_touching_allowed(self):
        book = Archive()
        self.assertEqual(book.post('A', 'g', 0, 6, 3, ('pa',)).status, 'posted')
        self.assertEqual(book.post('B', 'g', 3, 9, 4, ('pb',)).status, 'coverage_taken')
        self.assertEqual(book.post('C', 'g', 6, 12, 5, ('pc',)).status, 'posted')
        self.assertEqual(book.post('D', 'other', 3, 9, 7, ('pd',)).status, 'posted')
        self.assertEqual(book.total_for('g'), (2, 8))
        self.assertEqual(book.total_for('other'), (1, 7))

    def test_batch_mutex_is_deterministic_in_operator_order(self):
        commands = [packet('g', 'pa', 0, 6, 3), packet('g', 'pb', 3, 9, 4),
                    quote('g', 'A', 0, 6), quote('g', 'B', 3, 9),
                    {'op': 'settle', 'shifts': ['A', 'B']}]
        rows = send(commands)
        self.assertEqual([r['status'] for r in rows[2:]], ['posted', 'coverage_taken'])
        reversed_batch = commands[:4] + [{'op': 'settle', 'shifts': ['B', 'A']}]
        rows = send(reversed_batch)
        self.assertEqual([r['status'] for r in rows[2:]], ['posted', 'coverage_taken'])
        self.assertEqual(rows[2]['settlement'], 'B')


class SessionChainFlowTests(unittest.TestCase):
    def test_load_shape_flow_publishes_every_shift(self):
        commands = []
        n = 24
        expected = 0
        for i in range(n):
            s = 6 * i
            x0, x1, x2 = i % 5, (i * 2) % 6, (i * 3) % 7
            expected += x0 + x1 + x2
            commands += [packet('g', f's{i}-a', s, s + 2, x0),
                         packet('g', f's{i}-b', s + 2, s + 4, x1),
                         packet('g', f's{i}-c', s + 4, s + 6, x2),
                         packet('g', f's{i}-pre', s, s + 4, x0 + x1)]
        for i in range(n):
            s = 6 * i
            x0, x1, x2 = i % 5, (i * 2) % 6, (i * 3) % 7
            commands += [quote('g', f's{i}', s, s + 6),
                         packet('g', f's{i}-post', s + 2, s + 6, x1 + x2),
                         {'op': 'settle', 'shifts': [f's{i}']}]
        commands.append({'op': 'read', 'station': 'g'})
        for block in (65536, 7, 1):
            with self.subTest(block=block):
                rows = send(commands, block)
                quotes = [r for r in rows if 'quote' in r]
                settlements = [r for r in rows if 'settlement' in r]
                ledger = rows[-1]
                self.assertEqual(len(quotes), n)
                self.assertTrue(all(q['evidence'] == 'agreed' for q in quotes))
                self.assertEqual([s['status'] for s in settlements], ['posted'] * n)
                self.assertEqual(len(ledger['rows']), n)
                self.assertEqual(ledger['tips'], expected)
                self.assertEqual(ledger['rows'][0]['packets'], ['s0-a', 's0-b', 's0-c'])

    def test_quote_before_contradiction_rejected_others_continue(self):
        commands = [
            packet('ridge', 'a', 0, 6, 3), packet('ridge', 'b', 6, 10, 4),
            packet('ridge', 'c', 10, 16, 5),
            quote('ridge', 'north', 0, 10), quote('ridge', 'south', 6, 16),
            packet('ridge', 'late', 0, 10, 8),
            {'op': 'settle', 'shifts': ['north', 'south']},
            {'op': 'read', 'station': 'ridge'},
            {'op': 'trace', 'shift': 'south'},
        ]
        rows = send(commands)
        self.assertEqual(rows[2], {'settlement': 'north', 'status': 'evidence_disputed'})
        self.assertEqual(rows[3], {'settlement': 'south', 'status': 'posted'})
        self.assertEqual(rows[4]['tips'], 9)
        self.assertEqual(rows[5]['outcome'], 'verified')


if __name__ == '__main__':
    unittest.main()

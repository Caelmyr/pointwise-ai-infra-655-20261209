import unittest

from rainledger.telemetry import (Coverage, CoverageService, EvidenceStatus, ObservationStore,
                                  Packet, PacketConflict, StationStats, coverage_for_trace,
                                  covers_interval, observed_bounds)


class TestPacketStoreTests(unittest.TestCase):
    def setUp(self):
        self.store = ObservationStore()

    def test_late_record_updates_first_minute(self):
        later = Packet('ridge', '002', 5, 9, 7)
        first = Packet('ridge', '001', 0, 5, 2)
        self.assertTrue(self.store.add(later))
        self.assertTrue(self.store.add(first))
        self.assertEqual(self.store.stats('ridge'), StationStats(2, 0, 9, 2))
        self.assertEqual(self.store.starting('ridge', 0, 5), (first,))
        self.assertEqual(tuple(self.store.observations('ridge')), (later, first))

    def test_idempotence_is_station_local(self):
        report = Packet('ridge', 'a', 0, 1, 5)
        self.assertTrue(self.store.add(report))
        self.assertFalse(self.store.add(report))
        self.assertEqual(self.store.station_revision('ridge'), 1)
        with self.assertRaises(PacketConflict):
            self.store.add(Packet('ridge', 'a', 0, 1, 6))
        self.assertEqual(self.store.packet('ridge', 'a'), report)
        self.assertTrue(self.store.add(Packet('river', 'a', 0, 1, 6)))
        self.assertEqual(self.store.packet('river', 'a').tips, 6)

    def test_station_lookup_filters_observations_by_endpoint(self):
        short = Packet('R', 'S', 0, 3, 1)
        long = Packet('R', 'L', 0, 6, 2)
        off = Packet('R', 'off', 1, 3, 6)
        other = Packet('V', 'S', 0, 3, 4)
        for row in [short, long, off, other]:
            self.store.add(row)
        self.assertEqual(self.store.starting('R', 0, 3), (short,))
        self.assertEqual(self.store.starting('R', 0, 6), (short, long))
        self.assertEqual(self.store.starting('V', 0, 3), (other,))

    def test_unknown_station_diagnostics_are_empty(self):
        self.assertEqual(self.store.stats('absent'), StationStats(0, None, None, 0))
        self.assertEqual(self.store.station_revision('absent'), 0)
        self.assertIsNone(self.store.packet('absent', 'a'))
        self.assertEqual(tuple(self.store.observations('absent')), ())

    def test_bounds_reports_only_observed_counts(self):
        for row in [Packet('R', 'i', 2, 3, 2), Packet('R', 'j', 2, 3, 7),
                    Packet('R', 'k', 2, 6, 9), Packet('Q', 'i', 2, 3, 0)]:
            self.store.add(row)
        self.assertEqual(observed_bounds(self.store, 'R', 2, 3).public(),
                         {'bounds': 'R', 'start': 2, 'end': 3, 'reports': 2, 'min_tips': 2, 'max_tips': 7})
        self.assertEqual(observed_bounds(self.store, 'Q', 2, 3).min_tips, 0)
        self.assertIsNone(observed_bounds(self.store, 'R', 0, 1).min_tips)


class TestTraceCoverageTests(unittest.TestCase):
    def test_cited_packets_satisfy_full_amount(self):
        trace = [Packet('R', 'x', 2, 4, 0), Packet('R', 'y', 4, 8, 11)]
        self.assertTrue(covers_interval(trace, 'R', 2, 8))
        self.assertEqual(coverage_for_trace(iter(trace), 'R', 2, 8),
                         Coverage(EvidenceStatus.AGREED, 11, ('x', 'y')))

    def test_manual_audit_rejects_gap_and_mixed_station(self):
        first = Packet('R', 'a', 0, 2, 7)
        cases = [[first, Packet('R', 'b', 3, 5, 6)], [first, Packet('E', 'b', 2, 5, 6)],
                 [first, Packet('R', 'c', 1, 5, 6)]]
        for trace in cases:
            with self.subTest(trace=trace):
                self.assertFalse(covers_interval(trace, 'R', 0, 5))
                self.assertEqual(coverage_for_trace(trace, 'R', 0, 5).status, EvidenceStatus.INCOMPLETE)

    def test_direct_coverage_can_certify_dry_minutes(self):
        store = ObservationStore()
        store.add(Packet('R', 'dry', 20, 30, 0))
        self.assertEqual(CoverageService(store).inspect('R', 20, 30),
                         Coverage(EvidenceStatus.AGREED, 0, ('dry',)))
        self.assertEqual(CoverageService(store).inspect('R', 20, 31).status, EvidenceStatus.INCOMPLETE)

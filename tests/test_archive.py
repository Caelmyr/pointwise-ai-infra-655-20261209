import unittest

from rainledger.archive import Archive


class TestArchiveTests(unittest.TestCase):
    def setUp(self):
        self.archive = Archive()

    def post(self, name, start, end, tips, station='ridge'):
        return self.archive.post(name, station, start, end, tips, (f'packet-{name}',)).status

    def test_touching_windows_filter_independently(self):
        # TRAP-23
        self.assertEqual(self.post('a', 0, 5, 3), 'posted')
        self.assertEqual(self.post('b', 5, 10, 9), 'posted')
        self.assertEqual(self.archive.read('ridge', 0, 5).total, 3)
        self.assertEqual(self.archive.read('ridge', 5, 10).total, 9)
        record = self.archive.read('ridge', 4, 6)
        self.assertEqual([row.shift for row in record.rows], ['a', 'b'])
        self.assertEqual(record.total, 12)

    def test_same_window_stays_station_local(self):
        self.assertEqual(self.post('a', 0, 5, 1), 'posted')
        self.assertEqual(self.post('b', 0, 5, 2), 'coverage_taken')
        self.assertEqual(self.post('c', 0, 5, 4, 'river'), 'posted')
        self.assertEqual(self.archive.total_for('ridge'), (1, 1))
        self.assertEqual(self.archive.total_for('river'), (1, 4))
        self.assertIsNone(self.archive.result_for('b'))

    def test_shift_replay_never_duplicates_totals(self):
        self.assertEqual(self.post('A', 2, 3, 4), 'posted')
        self.assertEqual(self.post('A', 2, 3, 4), 'already_posted')
        self.assertEqual(self.post('A', 2, 3, 5), 'shift_taken')
        self.assertEqual(self.archive.read('ridge').total, 4)
        self.assertEqual(self.archive.result_for('A').tips, 4)

    def test_read_order_is_by_interval_and_audit_receipts_remain_whole(self):
        for name, start, end, tips in [('late', 10, 15, 2), ('early', 0, 7, 6), ('middle', 7, 10, 3)]:
            self.assertEqual(self.post(name, start, end, tips), 'posted')
        view = self.archive.read('ridge', 9, 12).public()
        self.assertEqual(view['tips'], 5)
        self.assertEqual([row['shift'] for row in view['rows']], ['middle', 'late'])
        self.assertEqual(view['rows'][0]['packets'], ['packet-middle'])
        self.assertEqual(view['rows'][0]['start'], 7)

    def test_empty_station_does_not_pollute_amount_or_other_receipts(self):
        self.assertEqual(self.archive.total_for('absent'), (0, 0))
        self.assertEqual(self.archive.read('absent').public(), {'station': 'absent', 'rows': [], 'tips': 0})
        self.assertEqual(self.post('A', 0, 2, 5), 'posted')
        self.assertEqual(self.archive.total_for('absent'), (0, 0))
        self.assertIsNone(self.archive.result_for('B'))

    def test_read_with_invalid_bounds_is_rejected_without_changing_book(self):
        self.post('A', 2, 5, 3)
        for bounds in [(3, 2), (2, None), (None, 3), (2, 2)]:
            with self.subTest(bounds=bounds), self.assertRaises(ValueError):
                self.archive.read('ridge', *bounds)
        self.assertEqual(self.archive.total_for('ridge'), (1, 3))

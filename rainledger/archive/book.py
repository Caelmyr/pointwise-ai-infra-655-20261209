"""Store station commitments and render their booked rainfall."""
from bisect import bisect_left

from .records import ArchivedShift, Settlement, StationLedger


class StationBook:
    def __init__(self):
        self._windows = {}
        self._time_order = []
        self._total = 0

    @property
    def count(self):
        return len(self._windows)

    @property
    def total(self):
        return self._total

    def conflicts(self, start, end):
        # The same shift window is the exact-key case.
        if (start, end) in self._windows:
            return True
        # Booked windows of one station are pairwise disjoint (touching is
        # allowed), so an overlapping window can only be the neighbour around
        # the sorted insertion point.  Half-open intervals: equality at an
        # endpoint (a.end == start or a.start == end) is not a conflict.
        order = self._time_order
        index = bisect_left(order, (start, end))
        if index > 0:
            previous_start, previous_end = order[index - 1]
            if previous_end > start:
                return True
        if index < len(order):
            next_start, _next_end = order[index]
            if next_start < end:
                return True
        return False

    def record(self, row):
        window = row.window_key()
        self._windows[window] = row
        self._time_order.insert(bisect_left(self._time_order, window), window)
        self._total += row.tips

    def inspect(self, start, end):
        if start is None:
            return tuple(self._windows[window] for window in self._time_order)
        end_index = bisect_left(self._time_order, (end,))
        return tuple(self._windows[window] for window in self._time_order[:end_index] if window[1] > start)


class Archive:
    def __init__(self):
        self._stations = {}
        self._by_shift = {}

    def result_for(self, shift):
        return self._by_shift.get(shift)

    def total_for(self, station):
        records = self._stations.get(station)
        return (records.count, records.total) if records is not None else (0, 0)

    def read(self, station, start=None, end=None):
        if (start is None) != (end is None) or (start is not None and not 0 <= start < end):
            raise ValueError('read requires both boundaries of a nonempty range')
        records = self._stations.get(station)
        available = () if records is None else records.inspect(start, end)
        return StationLedger(station, available)

    def post(self, shift, station, start, end, tips, packets):
        record = ArchivedShift(shift, station, start, end, tips, tuple(packets))
        existing = self._by_shift.get(shift)
        if existing is not None:
            return Settlement(shift, 'already_posted' if existing == record else 'shift_taken')
        records = self._stations.get(station)
        if records is None:
            records = StationBook()
            self._stations[station] = records
        if records.conflicts(start, end):
            return Settlement(shift, 'coverage_taken')
        records.record(record)
        self._by_shift[shift] = record
        return Settlement(shift, 'posted')

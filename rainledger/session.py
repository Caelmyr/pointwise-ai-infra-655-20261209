"""Connect the packet stream, pending shift tickets, and the station archive."""
from rainledger.archive import Archive, Settlement
from rainledger.handover import ShiftDesk, audit_record
from rainledger.telemetry import CoverageService, ObservationStore, Packet, PacketConflict, observed_bounds
from rainledger.transport import (BoundsCommand, CommandError, PacketCommand, QuoteCommand,
                                  ReadCommand, SettleCommand, StatusCommand, TraceCommand, decode)


class Session:
    def __init__(self):
        self.observations = ObservationStore()
        self.desk = ShiftDesk(CoverageService(self.observations))
        self.archive = Archive()

    def settle(self, shifts):
        for shift in shifts:
            existing = self.archive.result_for(shift)
            if existing is not None:
                yield Settlement(shift, 'already_posted').public()
                continue
            ticket = self.desk.ticket(shift)
            if ticket is None:
                yield Settlement(shift, 'no_quote').public()
                continue
            if not self.desk.verify(ticket):
                yield Settlement(shift, 'evidence_disputed').public()
                continue
            row = ticket.row
            outcome = self.archive.post(row.shift, row.station, row.start, row.end, row.tips, row.packets)
            if outcome.status == 'posted':
                self.desk.abandon(shift)
            yield outcome.public()

    def station_status(self, station):
        stats = self.observations.stats(station)
        count, tips = self.archive.total_for(station)
        return {'status': station, 'packets': stats.packets, 'first': stats.first_minute,
                'last': stats.last_minute, 'revision': stats.revision, 'posted': count, 'tips': tips}

    def execute(self, command):
        if isinstance(command, PacketCommand):
            self.observations.add(Packet(command.station, command.identifier, command.start, command.end,
                                         command.tips))
        elif isinstance(command, QuoteCommand):
            yield self.desk.quote(command.shift, command.station, command.start, command.end).public()
        elif isinstance(command, SettleCommand):
            yield from self.settle(command.shifts)
        elif isinstance(command, ReadCommand):
            yield self.archive.read(command.station, command.start, command.end).public()
        elif isinstance(command, StatusCommand):
            yield self.station_status(command.station)
        elif isinstance(command, TraceCommand):
            posted = self.archive.result_for(command.shift)
            yield audit_record(command.shift, posted, self.observations.packet).public()
        elif isinstance(command, BoundsCommand):
            yield observed_bounds(self.observations, command.station, command.start, command.end).public()
        else:
            raise TypeError(f'unknown command type {type(command).__name__}')

    def response(self, frame):
        if frame.error is not None:
            yield {'line': frame.line, 'error': frame.error}
            return
        try:
            yield from self.execute(decode(frame.body))
        except CommandError as exc:
            yield {'line': frame.line, 'error': exc.code, 'field': exc.field}
        except PacketConflict:
            yield {'line': frame.line, 'error': 'packet_identifier_reused', 'field': 'id'}

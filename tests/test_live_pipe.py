import json
import os
from pathlib import Path
import selectors
import subprocess
import sys
import unittest


EXAMPLE = Path(__file__).resolve().parent.parent / 'sample_data' / 'ridge-session.jsonl'


class TestLivePipe(unittest.TestCase):
    def start(self, size=32768):
        process = subprocess.Popen([sys.executable, '-m', 'rainledger', '--block-size', str(size)],
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, bufsize=0)
        self.addCleanup(self.finish, process)
        return process

    @staticmethod
    def finish(process):
        if process.poll() is None:
            process.kill()
        process.wait(timeout=5)
        for stream in (process.stdin, process.stdout, process.stderr):
            stream.close()

    def receive(self, process):
        with selectors.DefaultSelector() as selector:
            selector.register(process.stdout, selectors.EVENT_READ)
            result = bytearray()
            while not result.endswith(b'\n'):
                self.assertTrue(selector.select(timeout=3), 'timed out awaiting line on open input')
                byte = os.read(process.stdout.fileno(), 1)
                self.assertTrue(byte, bytes(result))
                result.extend(byte)
        return json.loads(result)

    def write(self, process, data):
        written = process.stdin.write(data)
        self.assertEqual(written, len(data))
        process.stdin.flush()

    def test_unclosed_input_can_quote_and_settle_in_separate_writes(self):
        process = self.start()
        packet, status, quote, settle, read = EXAMPLE.read_bytes().splitlines(keepends=True)
        self.write(process, packet + status)
        status_row = self.receive(process)
        self.assertEqual(status_row['revision'], 1)
        self.assertEqual(status_row['posted'], 0)
        self.write(process, quote[:17])
        with selectors.DefaultSelector() as selector:
            selector.register(process.stdout, selectors.EVENT_READ)
            self.assertEqual(selector.select(timeout=0.03), [])
        self.write(process, quote[17:])
        preview = self.receive(process)
        self.assertEqual(preview['evidence'], 'agreed')
        self.assertEqual(preview['row']['tips'], 6)
        self.write(process, settle)
        self.assertEqual(self.receive(process), {'settlement': 'morning', 'status': 'posted'})
        self.write(process, read)
        ledger = self.receive(process)
        self.assertEqual(ledger['rows'][0]['packets'], ['ridge-90'])
        self.assertEqual(ledger['tips'], 6)
        process.stdin.close()
        self.assertEqual(process.wait(timeout=3), 0)
        self.assertEqual(process.stderr.read(), b'')

    def test_partial_garbage_is_reported_after_eof(self):
        process = self.start(3)
        self.write(process, b'{"op":"status","station":"ridge"}\n{"op":"packet"')
        first = self.receive(process)
        self.assertEqual(first['status'], 'ridge')
        self.assertEqual(first['tips'], 0)
        process.stdin.close()
        self.assertEqual(self.receive(process), {'line': 2, 'error': 'invalid_json'})
        self.assertEqual(process.wait(timeout=3), 0)

    def test_parser_errors_leave_station_counters_unchanged(self):
        process = self.start(7)
        bad = ['{"op":"status","station":"Q","station":"R"}',
               '{"op":"packet","station":"Q","id":"a","start":0,"end":2,"tips":Infinity}',
               '{"op":"packet","station":"Q","id":"a","start":0,"end":2,"tips":3,"count":4}']
        for record, code in zip(bad, ('duplicate_property', 'invalid_number', 'unknown_field'), strict=True):
            self.write(process, (record + '\n').encode())
            self.assertEqual(self.receive(process)['error'], code)
        self.write(process, b'{"op":"status","station":"Q"}\n')
        self.assertEqual(self.receive(process)['packets'], 0)
        process.stdin.close()
        self.assertEqual(process.wait(timeout=3), 0)

    def test_large_rejected_record_leaves_next_read_available(self):
        process = self.start(8192)
        record = b'x' * 65537
        for start in range(0, len(record), 2048):
            self.write(process, record[start:start + 2048])
        self.write(process, b'\r\n{"op":"status","station":"R"}\n')
        self.assertEqual(self.receive(process), {'line': 1, 'error': 'record_too_long'})
        status = self.receive(process)
        self.assertEqual(status['status'], 'R')
        self.assertEqual(status['posted'], 0)
        process.stdin.close()
        self.assertEqual(process.wait(timeout=3), 0)

    def test_nesting_ceiling_counts_structural_delimiters_and_resets(self):
        process = self.start(9)
        nested = b'[' * 65 + b'0' + b']' * 65
        self.write(process, nested + b'\n')
        self.assertEqual(self.receive(process), {'line': 1, 'error': 'invalid_json'})
        station = 'ridge' + '{' * 70
        self.write(process, (json.dumps({'op': 'status', 'station': station}) + '\n').encode())
        self.assertEqual(self.receive(process)['status'], station)
        self.write(process, b'{"op":"status","station":"river"}\n')
        self.assertEqual(self.receive(process)['status'], 'river')
        process.stdin.close()
        self.assertEqual(process.wait(timeout=3), 0)

    def test_final_valid_command_without_delimiter_is_delivered_after_eof(self):
        process = self.start(11)
        self.write(process, b'{"op":"status","station":"river"}')
        with selectors.DefaultSelector() as selector:
            selector.register(process.stdout, selectors.EVENT_READ)
            self.assertEqual(selector.select(timeout=0.03), [])
        process.stdin.close()
        record = self.receive(process)
        self.assertEqual(record['status'], 'river')
        self.assertIsNone(record['last'])
        self.assertEqual(process.wait(timeout=3), 0)

    def test_block_option_rejects_out_of_range_before_reading(self):
        command = [sys.executable, '-m', 'rainledger', '--block-size']
        for value in ['-1', '262145', 'large']:
            with self.subTest(value=value):
                completed = subprocess.run(command + [value], input=b'', capture_output=True, timeout=3)
                self.assertEqual(completed.returncode, 2)
                self.assertEqual(completed.stdout, b'')
                self.assertIn(b'argument --block-size:', completed.stderr)

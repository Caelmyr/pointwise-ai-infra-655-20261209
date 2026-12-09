import io
import json
from pathlib import Path
import subprocess
import sys
import unittest

from rainledger.__main__ import serve


SAMPLES = Path(__file__).parent.parent / 'sample_data'


def settle(*shifts):
    return dict(op='settle', shifts=list(shifts))


def encode(commands):
    return ''.join(json.dumps(command, ensure_ascii=False) + '\n' for command in commands).encode()


def send(data, block=65536):
    output = io.StringIO()
    serve(io.BytesIO(data), output, block)
    return [json.loads(line) for line in output.getvalue().splitlines()]


class TestSessionTests(unittest.TestCase):
    def test_public_example_is_replayed_through_subprocess(self):
        data = (SAMPLES / 'ridge-session.jsonl').read_bytes()
        result = subprocess.run([sys.executable, '-m', 'rainledger'], input=data, check=True, capture_output=True)
        rows = [json.loads(line) for line in result.stdout.splitlines()]
        self.assertEqual(rows[0]['status'], '东站')
        self.assertEqual(rows[0]['posted'], 0)
        self.assertEqual(rows[1]['row']['tips'], 6)
        self.assertEqual(rows[2], {'settlement': 'morning', 'status': 'posted'})
        self.assertEqual(rows[3]['tips'], 6)
        self.assertFalse(result.stderr)

    def test_interface_read_block_option_preserves_byte_identical_results(self):
        # TRAP-55
        data = (SAMPLES / 'ridge-session.jsonl').read_bytes()
        expected = subprocess.run([sys.executable, '-m', 'rainledger'], input=data, check=True, capture_output=True).stdout
        for size in [1, 7, 31]:
            with self.subTest(size=size):
                result = subprocess.run([sys.executable, '-m', 'rainledger', '--block-size', str(size)],
                                        input=data, check=True, capture_output=True)
                self.assertEqual(result.stdout, expected)

    def test_replay_and_trace_keep_archive_immutable(self):
        # TRAP-57
        seed = (SAMPLES / 'ridge-session.jsonl').read_bytes()
        data = seed + encode([settle('missing', 'morning'), {'op': 'trace', 'shift': 'morning'},
                              {'op': 'trace', 'shift': 'missing'}, {'op': 'status', 'station': '东站'}])
        rows = send(data)
        self.assertEqual([row['status'] for row in rows[4:6]], ['no_quote', 'already_posted'])
        self.assertEqual(rows[6], {'trace': 'morning', 'station': '东站', 'outcome': 'verified',
                                   'readings': [{'id': 'ridge-90', 'start': 0, 'end': 10, 'tips': 6}]})
        self.assertEqual(rows[7]['outcome'], 'not_posted')
        self.assertEqual(rows[8]['posted'], 1)
        self.assertEqual(rows[8]['tips'], 6)

    def test_competing_packet_replay_has_no_partial_effect(self):
        seed = (SAMPLES / 'ridge-session.jsonl').read_bytes()
        data = seed + encode([{'op': 'packet', 'station': '东站', 'start': 0, 'end': 10, 'id': 'ridge-90', 'tips': 0},
                              {'op': 'trace', 'shift': 'morning'},
                              {'op': 'status', 'station': '东站'},
                              {'op': 'bounds', 'station': '东站', 'start': 0, 'end': 10}])
        results = send(data, 3)
        self.assertEqual(results[4], {'line': 6, 'error': 'packet_identifier_reused', 'field': 'id'})
        self.assertEqual(results[5]['readings'][0]['tips'], 6)
        self.assertEqual(results[6]['packets'], 1)
        self.assertEqual(results[7]['min_tips'], 6)

    def test_dry_station_can_be_posted_and_read_by_range(self):
        data = encode([{'op': 'packet', 'station': 'd', 'id': 'dry', 'start': 1, 'end': 10, 'tips': 0},
                       {'op': 'quote', 'station': 'd', 'shift': 'quiet', 'start': 1, 'end': 10}, settle('quiet'),
                       {'op': 'read', 'station': 'd', 'start': 1, 'end': 2},
                       {'op': 'read', 'station': 'd', 'start': 10, 'end': 11}])
        quote, posting, available, empty = send(data)
        self.assertEqual(quote['evidence'], 'agreed')
        self.assertEqual(posting['status'], 'posted')
        self.assertEqual(available['rows'][0]['shift'], 'quiet')
        self.assertEqual(available['tips'], 0)
        self.assertEqual(empty['rows'], [])

    def test_same_gauge_id_independently_used_by_two_stations(self):
        commands = []
        for name in ['north', 'south']:
            commands.append({'op': 'packet', 'station': name, 'start': 0, 'end': 2, 'id': 'same', 'tips': 11})
            commands.append({'op': 'quote', 'station': name, 'start': 0, 'end': 2, 'shift': name})
        commands.extend([settle('north', 'south'), {'op': 'trace', 'shift': 'south'}])
        rows = send(encode(commands), 11)
        self.assertEqual([row['status'] for row in rows[2:4]], ['posted', 'posted'])
        self.assertEqual(rows[4]['station'], 'south')
        self.assertEqual(rows[4]['readings'][0]['id'], 'same')

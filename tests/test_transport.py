import codecs
import io
import json
import unittest

from rainledger.transport import (BoundsCommand, CommandError, FrameReader, PacketCommand,
                                  QuoteCommand, ReadCommand, SettleCommand, decode, records)


class TestFramingTests(unittest.TestCase):
    def test_bom_and_unicode_arrive_one_byte_at_a_time(self):
        # TRAP-56
        wire = codecs.BOM_UTF8 + '{"op":"status","station":"东站"}\r\n'.encode()
        reader = FrameReader()
        actual = [frame for byte in wire for frame in reader.feed(bytes([byte]))]
        self.assertEqual(len(actual), 1)
        self.assertEqual(actual[0].line, 1)
        self.assertEqual(actual[0].body, {'op': 'status', 'station': '东站'})
        self.assertIsNone(reader.finish())

    def test_transport_recovers_after_bad_record(self):
        received = list(records(io.BytesIO(b'\xff\n   \n{}\n{\n[]'), 2))
        self.assertEqual([row.line for row in received], [1, 3, 4, 5])
        self.assertEqual(received[0].error, 'invalid_utf8')
        self.assertEqual(received[1].body, {})
        self.assertEqual(received[2].error, 'invalid_json')
        self.assertEqual(received[3].body, [])

    def test_exact_body_length_and_overflow_use_same_resync(self):
        # TRAP-58
        encoded = b'12345678\n123456789\n{}\n'
        for chunk_size in [1, 3, 16]:
            with self.subTest(chunk_size=chunk_size):
                output = list(records(io.BytesIO(encoded), chunk_size, limit=8))
                self.assertEqual(output[0].body, 12345678)
                self.assertEqual(output[1].error, 'record_too_long')
                self.assertEqual(output[2].body, {})
                self.assertEqual(output[2].line, 3)

    def test_final_partial_is_reported_once(self):
        reader = FrameReader()
        self.assertEqual(list(reader.feed(b'{')), [])
        self.assertEqual(reader.finish().error, 'invalid_json')
        self.assertIsNone(reader.finish())
        with self.assertRaisesRegex(ValueError, 'closed'):
            list(reader.feed(b'{}\n'))

    def test_empty_final_line_does_not_produce_an_object(self):
        data = io.BytesIO(b'\r\n   \n\t')
        self.assertEqual(list(records(data, 2)), [])

    def test_json_escaped_newline_does_not_break_framing(self):
        encoded = (json.dumps({'text': 'line one\nline two'}) + '\n{}\n').encode()
        one, two = records(io.BytesIO(encoded), 1)
        self.assertEqual(one.body, {'text': 'line one\nline two'})
        self.assertEqual(two.body, {})
        self.assertEqual(two.line, 2)


class TestCommandTests(unittest.TestCase):
    def test_maximum_minute_and_zero_tips_remain_integers(self):
        command = decode({'op': 'packet', 'station': '北', 'id': '007',
                          'start': 9007199254740990, 'end': 9007199254740991, 'tips': 0})
        self.assertEqual(command, PacketCommand('北', '007', 9007199254740990, 9007199254740991, 0))

    def test_boolean_is_not_a_counter(self):
        request = {'op': 'packet', 'station': 'r', 'id': 'p', 'start': 0, 'end': 1, 'tips': False}
        with self.assertRaises(CommandError) as raised:
            decode(request)
        self.assertEqual((raised.exception.code, raised.exception.field), ('integer_out_of_range', 'tips'))

    def test_settlement_preserves_operator_order(self):
        self.assertEqual(decode({'op': 'settle', 'shifts': ['B', 'A', 'B']}), SettleCommand(('B', 'A', 'B')))
        with self.assertRaisesRegex(CommandError, 'invalid_batch_size'):
            decode({'op': 'settle', 'shifts': []})

    def test_read_requires_both_boundaries_or_neither(self):
        self.assertEqual(decode({'op': 'read', 'station': 'r'}), ReadCommand('r', None, None))
        self.assertEqual(decode({'op': 'read', 'station': 'r', 'start': 3, 'end': 5}), ReadCommand('r', 3, 5))
        with self.assertRaisesRegex(CommandError, 'end'):
            decode({'op': 'read', 'station': 'r', 'start': 3})

    def test_quote_and_bounds_preserve_field_meaning(self):
        fields = {'station': 'r', 'start': 9, 'end': 13}
        self.assertEqual(decode({'op': 'quote', 'shift': '晚班', **fields}), QuoteCommand('r', '晚班', 9, 13))
        self.assertEqual(decode({'op': 'bounds', **fields}), BoundsCommand('r', 9, 13))

    def test_unknown_operation_and_array_get_explicit_reasons(self):
        for item, code in [(None, 'expected_object'), ([], 'expected_object'),
                           ({'op': 'hold'}, 'unknown_operation')]:
            with self.subTest(item=item), self.assertRaisesRegex(CommandError, code):
                decode(item)

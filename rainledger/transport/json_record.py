"""Reject ambiguous JSON properties and values before command decoding."""
import json


class DuplicateProperty(ValueError):
    """A JSON object contained a property more than once."""


class InvalidNumber(ValueError):
    """A JSON value used a non-JSON IEEE floating-point spelling."""


def unambiguous_object(pairs):
    output = {}
    for key, value in pairs:
        if key in output:
            raise DuplicateProperty(key)
        output[key] = value
    return output


def finite_spelling(value):
    raise InvalidNumber(value)


def decode_record(data):
    text = data.decode('utf-8', errors='strict')
    if text.count('[') + text.count('{') > 64 and excess_depth(text):
        raise ValueError('record nesting exceeds protocol limit')
    return json.loads(text, object_pairs_hook=unambiguous_object, parse_constant=finite_spelling)


def excess_depth(text, maximum=64):
    depth = 0
    quoted = False
    escaped = False
    for character in text:
        if escaped:
            escaped = False
        elif quoted:
            if character == '\\':
                escaped = True
            elif character == '"':
                quoted = False
        elif character == '"':
            quoted = True
        elif character in '[{':
            depth += 1
            if depth > maximum:
                return True
        elif character in ']}':
            depth -= 1
    return False

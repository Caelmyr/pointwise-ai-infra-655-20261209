"""Run a rain station handover session on standard input and output."""
import argparse
import json
import sys

from rainledger.session import Session
from rainledger.transport import records


def argument_block(value):
    try:
        size = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError('read block must be an integer') from exc
    if not 1 <= size <= 262144:
        raise argparse.ArgumentTypeError('read block must be between 1 and 262144 bytes')
    return size


def serve(source, target, block_size):
    session = Session()
    for frame in records(source, block_size):
        for response in session.response(frame):
            target.write(json.dumps(response, ensure_ascii=False, separators=(',', ':')) + '\n')
            target.flush()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--block-size', type=argument_block, default=65536,
                        help='maximum byte block read from standard input')
    args = parser.parse_args(argv)
    serve(sys.stdin.buffer, sys.stdout, args.block_size)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

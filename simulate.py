"""Compare the Mac executable or Pico USB device with an independent order book."""
import argparse
import binascii
import random
import struct
import subprocess
import time
from contextlib import contextmanager

BUY, SELL, CANCEL, RESET = range(1, 5)
FILL, DONE, INVALID, DUPLICATE, FULL, MISSING = range(10, 16)
BODY = struct.Struct("<2sBBIIII")
FRAME_SIZE = BODY.size + 2


def encode(sequence, order):
    code, ident, price, size = order
    data = BODY.pack(b"PX", 1, code, sequence, ident, price, size)
    return data + struct.pack("<H", binascii.crc_hqx(data, 0xffff))


def receive(stream, sequence):
    packet = stream.read(FRAME_SIZE)
    if len(packet) != FRAME_SIZE:
        raise RuntimeError(f"Timeout or EOF on request {sequence}: {len(packet)} bytes")
    magic, version, code, seq, a, b, c = BODY.unpack(packet[:-2])
    crc = int.from_bytes(packet[-2:], "little")
    if magic != b"PX" or version != 1 or binascii.crc_hqx(packet[:-2], 0xffff) != crc:
        raise RuntimeError(f"Damaged report on request {sequence}")
    if seq != sequence:
        raise RuntimeError(f"Expected sequence {sequence}, received {seq}")
    return code, a, b, c


class Reference:
    """Dict iteration preserves arrival order. Tied prices keep the first entry."""
    def __init__(self):
        self.orders = {}

    def apply(self, order):
        side, ident, limit, quantity = order
        fills = []
        if side == RESET and not (ident or limit or quantity):
            self.orders.clear()
            return DONE, fills
        if not ident:
            return INVALID, fills
        if side == CANCEL and not (limit or quantity):
            return (DONE if self.orders.pop(ident, None) else MISSING), fills
        if side not in (BUY, SELL) or not limit or not quantity:
            return INVALID, fills
        if ident in self.orders:
            return DUPLICATE, fills
        candidates = [(key, price, size) for key, (kind, price, size) in self.orders.items()
                      if kind != side and (price <= limit if side == BUY else price >= limit)]
        candidates.sort(key=lambda row: row[1], reverse=side == SELL)
        for key, price, size in candidates:
            traded = min(quantity, size)
            fills.append((key, price, traded))
            quantity -= traded
            if traded == size:
                del self.orders[key]
            else:
                self.orders[key][2] -= traded
            if not quantity:
                break
        if quantity:
            if len(self.orders) == 512:
                return FULL, fills
            self.orders[ident] = [side, limit, quantity]
        return DONE, fills

    def quotes(self):
        bids = [p for side, p, _ in self.orders.values() if side == BUY]
        asks = [p for side, p, _ in self.orders.values() if side == SELL]
        return max(bids, default=0), min(asks, default=0)


@contextmanager
def connect(port):
    if port:
        import serial
        with serial.Serial(port, 115200, timeout=5, write_timeout=5) as device:
            device.reset_input_buffer()
            yield device, device
    else:
        with subprocess.Popen(["./exchange"], stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE) as process:
            try:
                yield process.stdin, process.stdout
            finally:
                process.stdin.close()
        if process.returncode:
            raise RuntimeError(f"Engine exited with {process.returncode}")


def run(orders, port=None, window=16, verbose=False, corrupt=False):
    model = Reference()
    timings = []
    trades = 0
    rejected = 0
    with connect(port) as (writer, reader):
        if corrupt:
            damaged = bytearray(encode(99, (BUY, 999, 100, 1)))
            damaged[8] ^= 1
            writer.write(b"noise" + damaged)
        start = time.perf_counter()
        for base in range(0, len(orders), window):
            batch = list(enumerate(orders[base:base+window], start=base+1))
            writer.write(b"".join(encode(seq, order) for seq, order in batch))
            writer.flush()
            for seq, order in batch:
                status, expected = model.apply(order)
                actual = []
                while True:
                    code, a, b, c = receive(reader, seq)
                    if code != FILL:
                        break
                    actual.append((a, b, c))
                if (status, expected, model.quotes()) != (code, actual, (b, c)):
                    raise RuntimeError(f"Mismatch at {seq}, {order}: expected "
                                       f"{status, expected, model.quotes()}, got {code, actual, (b,c)}")
                if verbose:
                    for maker, price, size in actual:
                        print(f"  Trade: maker #{maker}, {size} shares at {price} cents")
                    print(f"Request {seq}: status={code} best bid={b} ask={c} (cents)")
                trades += len(actual)
                rejected += int(code != DONE)
                if order[0] != RESET:
                    timings.append(a)
        duration = time.perf_counter() - start
    timings.sort()
    print(f"PASS | {len(timings)} requests + reset | {trades} trades | {rejected} rejected | "
          f"{len(orders)/duration:.0f} verified requests/s including Python")
    if port and timings:
        print(f"Pico processing us: p50={timings[(len(timings)-1)//2]} "
              f"p99={timings[(99*len(timings)-1)//100]} max={max(timings)}")


RESET_BOOK = (RESET, 0, 0, 0)
DEMO = [RESET_BOOK, (SELL, 1, 10020, 5), (SELL, 2, 10010, 3),
        (SELL, 3, 10010, 4), (BUY, 4, 10020, 9), (CANCEL, 1, 0, 0)]


def random_orders(count, seed):
    rng = random.Random(seed)
    orders = [RESET_BOOK]
    for ident in range(1, count + 1):
        side = rng.choice([BUY, SELL])
        # Bias the limits toward crossing to keep a long run inside the slot budget.
        offset = 15 if side == BUY else -15
        price = rng.randint(9980, 10020) + offset
        orders.append((side, ident, price, rng.randint(1, 50)))
    return orders


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", help="Pico USB serial device, default is local executable")
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--count", type=int, default=10000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--window", type=int, default=16)
    args = parser.parse_args()
    if not 1 <= args.window <= 32 or not 1 <= args.count <= 1000000:
        parser.error("Use --window 1..32 and --count 1..1000000")
    run(DEMO if args.demo else random_orders(args.count, args.seed),
        args.port, args.window, args.demo)

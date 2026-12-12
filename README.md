# Pico Exchange

A single-symbol limit order book in C++17 for the dual-core Raspberry Pi Pico. A Python simulator sends synthetic orders and checks every execution, status and best quote against its own implementation. The same matching code runs on a Mac or Linux machine over standard input and output.

**Validation** · The desktop run with seed 42 matched 10,000 orders against the Python reference, producing 9,738 trades and zero rejections. The RP2040 firmware cross-compiles with Pico SDK 2.2.0. Physical board testing and hardware latency measurements are pending.

## Run on a Mac

Use a C++17 compiler, Make and Python 3.9+. On macOS, Xcode Command Line Tools provide the compiler and Make.

```sh
git clone https://github.com/SanjithPuv/pico-exchange.git
cd pico-exchange
make demo
make test
```

In the demo, seller 1 offers five shares at $100.20. Sellers 2 and 3 offer three and four shares at $100.10. A buyer accepts up to $100.20 for nine shares. The engine fills seller 2 first, then seller 3 at the same price, then two shares from seller 1. A cancellation removes the remaining three shares. A zero quote indicates an empty side.

## Run on an original Pico (RP2040)

1. Back up any program you want to keep. Flashing replaces the program on the board. Use the included [pico-exchange.uf2](pico-exchange.uf2) for the original Pico. A Pico 2 requires its own build.
2. Hold BOOTSEL while plugging the Pico into a USB data cable. Release it when the RPI-RP2 drive appears. Copy the UF2 to the drive and let the board reboot.
3. From the project folder, create a Python environment and identify the USB serial port.

```sh
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install pyserial
python3 -m serial.tools.list_ports -v
```

Replace the example port below with the Pico's actual port. Close any serial monitor first.

```sh
python3 simulate.py --port /dev/cu.usbmodem101 --demo
python3 simulate.py --port /dev/cu.usbmodem101 --count 10000 --seed 42
```

Each run clears the simulated book. A timeout, bad checksum, unexpected sequence or incorrect fill stops the run. If the port disappears, reconnect the board and list ports again. Try `--window 1` to isolate a transport problem. The default sends 16 requests per batch and checks all their reports before proceeding.

## Design

- **Core 0** decodes USB CDC input and sends reports. Two bounded, spinlock-protected Pico SDK queues hold 64 requests and 128 replies. They allocate storage during startup. Core 0 drains replies while waiting for request space.
- **Core 1** owns the book. A free list recycles 512 fixed slots with no per-order allocation. Two index-linked lists maintain price priority and FIFO ordering at equal prices. Each fill uses the resting order's price. Any unmatched remainder rests at its own limit.
- **Complexity** is O(1) for the best quote and slot recycling, O(n) for ID lookup, cancellation and sorted insertion. A sweep touches each matched order once. Runtime varies with book depth and reply queue pressure.
- **Profiling** uses the microsecond timer around matching, including any wait to enqueue fills. GP2 goes high around that interval. For an optional logic capture, use AD3 DIO0 on GP2 and a common ground. USB transport, input queue delay and final status transmission fall outside that interval. The printed requests per second include Python validation. The board reports p50, p99 and maximum processing time.
- **Tests** cover price priority, FIFO, partial fills, sweeps, cancellations, bad inputs, duplicate IDs, frame resynchronization, pool exhaustion and reuse. The Python model uses a dictionary and stable sort to check the C++ lists independently.

## Wire format

Each custom 22-byte little-endian frame uses Python format `<2sBBIIIIH`. The header is ASCII PX, version 1 and a one-byte opcode. Four unsigned 32-bit fields follow. A CRC-16/CCITT-FALSE over the first 20 bytes closes the frame. A corrupted frame is skipped while the decoder searches for the next valid header. Sequence numbers correlate replies. Retransmission and deduplication across sessions are outside the protocol.

| Opcode | Four fields |
| --- | --- |
| Buy 1, sell 2 | Sequence, nonzero active order ID, limit in cents, shares |
| Cancel 3 | Sequence, active order ID, 0, 0 |
| Reset 4 | Sequence, 0, 0, 0 |
| Fill 10 | Request sequence, resting ID, price in cents, shares executed |
| Final status | Request sequence, processing microseconds, best bid, best ask |

Final codes are 11 success, 12 invalid input, 13 active ID conflict, 14 full pool and 15 missing order. One request may produce many fills followed by one final status.

## Rebuild firmware

Install the [official SDK and Arm toolchain](https://www.raspberrypi.com/documentation/microcontrollers/c_sdk.html), initialize the SDK's TinyUSB submodule and set PICO_SDK_PATH to the SDK directory. With CMake and picotool available, run the following commands.

```sh
cmake -S . -B build -DPICO_BOARD=pico -DCMAKE_BUILD_TYPE=Release
cmake --build build --parallel
```

Flash the resulting `build/exchange.uf2`. The checked-in firmware targets RP2040 and was built with Arm GNU 13.3.Rel1. Its SHA-256 is `25d7b808511780401e1aeba56a41273128737e103ce57c0cd316fa15bcc85913`.

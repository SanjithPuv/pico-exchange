#include "wire.hpp"
#ifdef PICO_ON_DEVICE
#include "pico/stdlib.h"
#include "pico/multicore.h"
#include "pico/util/queue.h"
#else
#include <cstdio>
#include <chrono>
#endif
using namespace exchange;

static Book book;
static Decoder decoder;

#ifdef PICO_ON_DEVICE
static queue_t requests, replies;
static constexpr unsigned probe = 2;
static uint64_t micros() { return time_us_64(); }
static void sendMessage(Message m) { queue_add_blocking(&replies, &m); }
#else
static uint64_t micros() {
    using namespace std::chrono;
    return duration_cast<microseconds>(steady_clock::now().time_since_epoch()).count();
}
static void sendMessage(Message m) {
    auto frame = encode(m);
    fwrite(frame.bytes, 1, sizeof frame, stdout);
}
#endif

static void execute(Message request) {
#ifdef PICO_ON_DEVICE
    gpio_put(probe, true);
#endif
    uint64_t start = micros();
    Code status = book.process(request, sendMessage);
    uint32_t elapsed = static_cast<uint32_t>(micros() - start);
#ifdef PICO_ON_DEVICE
    gpio_put(probe, false);
#endif
    sendMessage({request.sequence, elapsed, book.best(0), book.best(1), status});
}

#ifdef PICO_ON_DEVICE
static void matchLoop() {
    while (true) {
        Message order;
        queue_remove_blocking(&requests, &order);
        execute(order);
    }
}

int main() {
    stdio_init_all();
    gpio_init(probe);
    gpio_set_dir(probe, GPIO_OUT);
    queue_init(&requests, sizeof(Message), 64);
    queue_init(&replies, sizeof(Message), 128);
    multicore_launch_core1(matchLoop);
    Message order{}, result{};
    bool pending = false;
    while (true) {
        // Keep draining replies even when the request queue fills.
        while (queue_try_remove(&replies, &result)) {
            Frame frame = encode(result);
            stdio_put_string(reinterpret_cast<const char *>(frame.bytes), sizeof frame, false, false);
        }
        if (pending) {
            pending = !queue_try_add(&requests, &order);
            continue;
        }
        int byte = getchar_timeout_us(0);
        if (byte >= 0 && decoder.feed(static_cast<uint8_t>(byte), order))
            pending = !queue_try_add(&requests, &order);
    }
}
#else
int main() {
    Message order{};
    int byte;
    while ((byte = getchar()) != EOF) {
        if (decoder.feed(static_cast<uint8_t>(byte), order)) {
            execute(order);
            fflush(stdout);
        }
    }
    return ferror(stdin) || ferror(stdout);
}
#endif

#pragma once
#include "engine.hpp"

namespace exchange {
// Little-endian on RP2040 and supported host builds. Never send struct padding.
#if __BYTE_ORDER__ != __ORDER_LITTLE_ENDIAN__
#error "This wire implementation needs a little-endian target"
#endif
struct Frame { uint8_t bytes[22]; };

inline uint16_t checksum(const uint8_t *bytes) {
    uint16_t crc = 0xffff;
    for (int i = 0; i < 20; ++i) {
        crc ^= uint16_t(bytes[i]) << 8;
        for (int bit = 0; bit < 8; ++bit)
            crc = (crc & 0x8000) ? (crc << 1) ^ 0x1021 : crc << 1;
    }
    return crc;
}

inline Frame encode(const Message &m) {
    Frame frame{{'P','X',1,m.code}};
    uint32_t fields[] = {m.sequence, m.id, m.price, m.quantity};
    memcpy(frame.bytes + 4, fields, sizeof fields);
    uint16_t crc = checksum(frame.bytes);
    memcpy(frame.bytes + 20, &crc, 2);
    return frame;
}

class Decoder {
    Frame frame{};
    unsigned used = 0;
public:
    bool feed(uint8_t byte, Message &out) {
        auto *b = frame.bytes;
        b[used++] = byte;
        if (used < sizeof frame) return false;
        uint16_t crc;
        memcpy(&crc, b + 20, 2);
        if (b[0] != 'P' || b[1] != 'X' || b[2] != 1 || crc != checksum(b)) {
            memmove(b, b + 1, --used);
            return false;
        }
        uint32_t fields[4];
        memcpy(fields, b + 4, sizeof fields);
        out = {fields[0], fields[1], fields[2], fields[3], b[3]};
        used = 0;
        return true;
    }
};
} // namespace exchange

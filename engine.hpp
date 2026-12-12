#pragma once
#include <cstdint>
#include <cstring>

namespace exchange {
enum Code : uint8_t {
    Buy = 1, Sell, Cancel, Reset,
    Fill = 10, Done, Invalid, Duplicate, Full, Missing
};

struct Message {
    uint32_t sequence, id, price, quantity;
    uint8_t code;
};

// One symbol. Each side is sorted best first, with older orders first on ties.
class Book {
    struct Node {
        uint32_t id, price, quantity;
        int next;
    };
    static constexpr int capacity = 512;
    Node pool[capacity];
    int head[2];
    int available;

    void clear() {
        head[0] = head[1] = -1;
        available = 0;
        for (int i = 0; i < capacity; ++i) pool[i].next = i + 1;
        pool[capacity - 1].next = -1;
    }

    // A link points to either the head index or the predecessor's next index.
    int *find(uint32_t id) {
        for (int &first : head) {
            for (int *link = &first; *link != -1; link = &pool[*link].next)
                if (pool[*link].id == id) return link;
        }
        return nullptr;
    }

    void release(int &link) {
        int slot = link;
        link = pool[slot].next;
        pool[slot].next = available;
        available = slot;
    }

    void rest(const Message &order, int side) {
        int *link = &head[side];
        while (*link != -1) {
            Node &other = pool[*link];
            if (side == 0 ? order.price > other.price : order.price < other.price) break;
            link = &other.next;
        }
        int slot = available;
        available = pool[slot].next;
        pool[slot] = {order.id, order.price, order.quantity, *link};
        *link = slot;
    }

public:
    Book() { clear(); }
    uint32_t best(int side) const {
        return head[side] == -1 ? 0 : pool[head[side]].price;
    }

    template<class Emit>
    Code process(Message order, Emit emit) {
        if (order.code == Reset) {
            if (order.id || order.price || order.quantity) return Invalid;
            clear();
            return Done;
        }
        if (!order.id) return Invalid;
        if (order.code == Cancel) {
            if (order.price || order.quantity) return Invalid;
            int *link = find(order.id);
            if (!link) return Missing;
            release(*link);
            return Done;
        }
        if ((order.code != Buy && order.code != Sell) || !order.price || !order.quantity)
            return Invalid;
        if (find(order.id)) return Duplicate;
        int side = order.code == Buy ? 0 : 1;
        int &opposite = head[1 - side];
        while (order.quantity && opposite != -1) {
            Node &maker = pool[opposite];
            if (side == 0 ? order.price < maker.price : order.price > maker.price) break;
            uint32_t size = order.quantity < maker.quantity ? order.quantity : maker.quantity;
            maker.quantity -= size;
            order.quantity -= size;
            emit(Message{order.sequence, maker.id, maker.price, size, Fill});
            if (!maker.quantity) release(opposite);
        }
        // A match leaving a remainder always frees at least one maker slot.
        if (order.quantity) {
            if (available == -1) return Full;
            rest(order, side);
        }
        return Done;
    }
};
} // namespace exchange

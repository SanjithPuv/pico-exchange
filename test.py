from simulate import BUY, SELL, CANCEL, RESET_BOOK, DEMO, run, random_orders

# The better price wins, then FIFO. Partial fill followed by cancellation.
run(DEMO, corrupt=True)
run([RESET_BOOK, (BUY, 1, 100, 7), (BUY, 1, 105, 8), (SELL, 2, 101, 3),
     (SELL, 3, 99, 0), (BUY, 4, 0, 2), (CANCEL, 9, 0, 0), (SELL, 5, 90, 9),
     (BUY, 6, 101, 5), (BUY, 7, 110, 10), (SELL, 8, 95, 2)])
# Exhaust the pool, cross a full book, reuse a slot, cancel, then sweep the book.
run([RESET_BOOK] + [(BUY, i, 500, 1) for i in range(1, 514)] +
    [(SELL, 514, 500, 1), (BUY, 515, 500, 1), (CANCEL, 200, 0, 0),
     (SELL, 516, 490, 600), (BUY, 517, 490, 89)])
run(random_orders(10000, 42))

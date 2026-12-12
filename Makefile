CXXFLAGS = -std=c++17 -O2 -Wall -Wextra -Wpedantic

exchange: main.cpp engine.hpp wire.hpp
	$(CXX) $(CXXFLAGS) main.cpp -o exchange

.PHONY: demo test
demo: exchange
	python3 simulate.py --demo

test: exchange
	python3 test.py

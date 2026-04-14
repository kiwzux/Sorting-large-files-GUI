CXX      = g++
CXXFLAGS = -O2 -std=c++17
TARGET   = external_sort_cpp

.PHONY: all build generate sort-py sort-cpp gui test clean

all: build

build:
	$(CXX) $(CXXFLAGS) -o $(TARGET) external_sort.cpp
	@echo "✓ C++ binary built: $(TARGET)"

generate:
	python3 generate_data.py data.csv 1.1

sort-py:
	python3 external_sort.py data.csv -o sorted.txt -k 0

sort-cpp:
	./$(TARGET) data.csv sorted_cpp.txt -k 0

gui:
	python3 gui.py

test:
	@echo "=== Smoke test ==="
	python3 generate_data.py _test.csv 0.01
	python3 external_sort.py _test.csv -o _sorted_test.txt -k score
	./$(TARGET) _test.csv _sorted_test_cpp.txt -k score
	@echo "=== Verify Python output ==="
	python3 -c "\
import csv; \
lines = open('_sorted_test.txt').readlines(); \
hdr = lines[0].split(','); \
col = hdr.index('score'); \
vals = [float(l.split(',')[col]) for l in lines[1:] if l.strip()]; \
ok = all(vals[i] <= vals[i+1] for i in range(len(vals)-1)); \
print('Python sort: OK' if ok else 'Python sort: FAILED')"
	@echo "=== Verify C++ output ==="
	python3 -c "\
import csv; \
lines = open('_sorted_test_cpp.txt').readlines(); \
hdr = lines[0].split(','); \
col = hdr.index('score'); \
vals = [float(l.split(',')[col]) for l in lines[1:] if l.strip()]; \
ok = all(vals[i] <= vals[i+1] for i in range(len(vals)-1)); \
print('C++ sort   : OK' if ok else 'C++ sort   : FAILED')"
	@rm -f _test.csv _sorted_test.txt _sorted_test_cpp.txt
	@echo "=== Smoke test complete ==="

clean:
	rm -f $(TARGET) sorted.txt sorted_cpp.txt data.csv
	rm -rf __pycache__

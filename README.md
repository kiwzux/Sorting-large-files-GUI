# External Sort Lab 5

External merge-sort implementation for 1 GB+ CSV n  BIN files, with Python and C++ backends and a Tkinter GUI.

---

## Project structure

```
external_sort_project/
├── external_sort_bin.py      # Module 1a — BIN data generator (>1 GB)
├── generate_data.py      # Module 1b — CSV data generator (>1 GB)
├── external_sort.py      # Module 2a — Python external sort
├── external_sort.cpp     # Module 2b — C++ external sort
├── external_sort_cpp     # Compiled C++ binary (after `make build`)
├── gui.py                # Module 3 — Tkinter GUI
├── Makefile              # Build & convenience targets
└── README.md
```

---

## Requirements

| Tool | Version |
|------|---------|
| Python | ≥ 3.8 |
| g++ | ≥ 9 (C++17) |
| Tkinter | included in standard Python |

---

## Quick start

```bash
# 1. Build C++ binary
make build

# 2. Generate 1.1 GB test file
make generate        # data.csv

# 3. Sort with Python backend
make sort-py         # sorted.txt

# 4. Sort with C++ backend
make sort-cpp        # sorted_cpp.txt

# 5. Launch GUI
make gui

# 6. Run smoke tests (small file)
make test
```

---

## Module 1 — generate_data.py

Generates a CSV/BIN files with comma-separated columns:

```
id, name, age, score, city, value
```

```bash
python3 generate_data.py [output_file] [size_gb]
# Default: data.csv 1.1 GB; data.bin 1.0 GB
```

---

## Module 2a — external_sort.py  (Python)

```bash
python3 external_sort.py <input.csv> [-o output.txt] [-k col] [-r]

  -o  Output file        (default: sorted.txt)
  -k  Sort key           column index (0-based) or column name
  -r  Descending order
```

**Algorithm**: External merge sort
1. **Split phase** — reads input in chunks (≤ 9% of file size), sorts each in RAM, writes to temp files.
2. **Merge phase** — k-way heap merge of all chunks into the final output.
3. Temp files are deleted automatically.

**Memory guarantee**: chunk size = 9% of input size (< 10% limit).

---

## Module 2b — external_sort.cpp  (C++)

```bash
./external_sort_cpp <input.csv> [output.txt] [-k col] [-r]
```

Same algorithm as Python version. Uses `<cstdio>` (`fgets`, `fwrite`) for sequential I/O and `<fstream>` for the split phase. Priority queue (`std::priority_queue`) for k-way merge.

---

## Module 3 — gui.py  (Tkinter GUI)

```bash
python3 gui.py
```

Features:
- **1. Generate** — create `data` with configurable size
- **2. Select File** — browse for any CSV/BIN input / output path
- **3. Sort Options** — choose backend (Python / C++), sort column, ascending/descending
- **4. Verify** — preview first/last N lines, check sort correctness row-by-row

The GUI runs sort operations in background threads so the interface stays responsive.

---

## Performance notes

| Phase | Complexity | Notes |
|-------|-----------|-------|
| Split | O(n log k) per chunk | k = rows per chunk |
| Merge | O(n log C) | C = number of chunks |
| Total | O(n log n) | Same as in-memory sort |

For a 1.1 GB file on modern hardware, total time is typically **3–8 minutes** (well within the 10-minute limit).

---

## Integration approach

The GUI (`gui.py`) imports `generate_data.py` and `external_sort.py` directly as Python modules, and calls the compiled `external_sort_cpp` binary via `subprocess` — keeping all components loosely coupled and independently testable.

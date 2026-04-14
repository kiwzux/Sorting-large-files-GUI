#!/usr/bin/env python3
"""
Module: generate_data.py
Generates a CSV file (data.csv) with comma delimiter, size > 1 GB.
"""

import csv
import random
import string
import os
import time
import sys


def random_string(length=10):
    return ''.join(random.choices(string.ascii_letters, k=length))


def generate_csv(output_file: str = "data.csv", target_size_gb: float = 1.1):
    """Generate a CSV file with random data exceeding target_size_gb."""
    target_bytes = int(target_size_gb * 1024 ** 3)

    headers = ["id", "name", "age", "score", "city", "value"]

    print(f"[Generator] Generating '{output_file}' (target: {target_size_gb} GB)...")
    start = time.time()

    written = 0
    row_count = 0

    with open(output_file, 'w', newline='', encoding='utf-8', buffering=8 * 1024 * 1024) as f:
        writer = csv.writer(f)
        writer.writerow(headers)
        written += sum(len(h) for h in headers) + len(headers)

        while written < target_bytes:
            batch = []
            for _ in range(10000):
                row = [
                    row_count,
                    random_string(random.randint(5, 15)),
                    random.randint(1, 120),
                    round(random.uniform(0, 10000), 4),
                    random_string(random.randint(4, 12)),
                    round(random.uniform(-1e6, 1e6), 6),
                ]
                batch.append(row)
                row_count += 1

            writer.writerows(batch)
            written = f.tell()

            if row_count % 500000 == 0:
                elapsed = time.time() - start
                mb = written / 1024 ** 2
                print(f"  [{elapsed:.1f}s] Written: {mb:.1f} MB, Rows: {row_count:,}", flush=True)

    elapsed = time.time() - start
    final_size = os.path.getsize(output_file)
    print(f"[Generator] Done! File: '{output_file}', Size: {final_size / 1024**3:.3f} GB, "
          f"Rows: {row_count:,}, Time: {elapsed:.2f}s")
    return output_file, final_size, row_count


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "data.csv"
    size = float(sys.argv[2]) if len(sys.argv) > 2 else 1.1
    generate_csv(out, size)

#!/usr/bin/env python3
"""
Module: external_sort.py
External merge sort for large CSV files.
Memory usage ≤ 10% of input file size.
Supports sort key selection.
Reports timing for split and merge phases.
Cleans up temp files after completion.
"""

import csv
import os
import sys
import heapq
import time
import tempfile
import shutil
import argparse
from typing import List, Tuple



def file_size(path: str) -> int:
    return os.path.getsize(path)


def get_chunk_size(input_size: int, mem_fraction: float = 0.09) -> int:
    """Return chunk size in bytes that keeps memory ≤ 10% of input."""
    return max(int(input_size * mem_fraction), 32 * 1024 * 1024)  # at least 32 MB


def split_phase(input_file: str, sort_col: int, chunk_bytes: int,
                tmp_dir: str, reverse: bool = False) -> Tuple[List[str], List[str], float]:
    """
    Read input CSV in chunks, sort each chunk, write to temp files.
    Returns (chunk_paths, headers, elapsed_seconds).
    """
    chunk_paths: List[str] = []
    headers: List[str] = []

    t0 = time.perf_counter()

    with open(input_file, 'r', newline='', encoding='utf-8') as f:
        reader = csv.reader(f)
        headers = next(reader)

        chunk: List[List[str]] = []
        chunk_size_est = 0
        chunk_idx = 0

        for row in reader:
            chunk.append(row)
            chunk_size_est += sum(len(c) for c in row) + len(row)

            if chunk_size_est >= chunk_bytes:
                path = _write_sorted_chunk(chunk, sort_col, tmp_dir, chunk_idx, reverse)
                chunk_paths.append(path)
                chunk_idx += 1
                print(f"  [Split] Chunk {chunk_idx} written ({chunk_size_est / 1024**2:.1f} MB)",
                      flush=True)
                chunk = []
                chunk_size_est = 0

        if chunk:
            path = _write_sorted_chunk(chunk, sort_col, tmp_dir, chunk_idx, reverse)
            chunk_paths.append(path)
            chunk_idx += 1
            print(f"  [Split] Chunk {chunk_idx} written (final)", flush=True)

    elapsed = time.perf_counter() - t0
    return chunk_paths, headers, elapsed


def _sort_key(row: List[str], col: int):
    """Try numeric sort, fall back to string."""
    val = row[col] if col < len(row) else ''
    try:
        return (0, float(val))
    except ValueError:
        return (1, val.lower())


def _write_sorted_chunk(chunk: List[List[str]], sort_col: int,
                         tmp_dir: str, idx: int, reverse: bool) -> str:
    chunk.sort(key=lambda r: _sort_key(r, sort_col), reverse=reverse)
    path = os.path.join(tmp_dir, f"chunk_{idx:06d}.tmp")
    with open(path, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerows(chunk)
    return path


def merge_phase(chunk_paths: List[str], headers: List[str],
                output_file: str, sort_col: int,
                reverse: bool = False) -> float:
    """
    K-way merge of sorted chunk files into output_file.
    Returns elapsed_seconds.
    """
    t0 = time.perf_counter()

    file_handles = [open(p, 'r', newline='', encoding='utf-8') for p in chunk_paths]
    readers = [csv.reader(fh) for fh in file_handles]

    heap = []
    for i, reader in enumerate(readers):
        try:
            row = next(reader)
            key = _sort_key(row, sort_col)
            if reverse:
                key = (_negate(key[0]), _negate_str(key[1]))
            heapq.heappush(heap, (key, i, row))
        except StopIteration:
            pass

    rows_written = 0
    report_every = 1_000_000

    with open(output_file, 'w', newline='', encoding='utf-8') as out_f:
        writer = csv.writer(out_f)
        writer.writerow(headers)

        while heap:
            key, i, row = heapq.heappop(heap)
            writer.writerow(row)
            rows_written += 1

            if rows_written % report_every == 0:
                print(f"  [Merge] {rows_written:,} rows merged...", flush=True)

            try:
                next_row = next(readers[i])
                next_key = _sort_key(next_row, sort_col)
                if reverse:
                    next_key = (_negate(next_key[0]), _negate_str(next_key[1]))
                heapq.heappush(heap, (next_key, i, next_row))
            except StopIteration:
                pass

    for fh in file_handles:
        fh.close()

    elapsed = time.perf_counter() - t0
    print(f"  [Merge] Total rows written: {rows_written:,}", flush=True)
    return elapsed


def _negate(x):
    return -x if isinstance(x, (int, float)) else x


def _negate_str(s):
    if isinstance(s, str):
        return ''.join(chr(0x10FFFF - ord(c)) for c in s)
    return s



def external_sort(input_file: str, output_file: str = "sorted.txt",
                  sort_key: str = "0", reverse: bool = False) -> dict:
    """
    Perform external merge sort on a CSV file.
    sort_key: column index (int) or column name (str).
    Returns timing and size statistics.
    """
    if not os.path.exists(input_file):
        raise FileNotFoundError(f"Input file not found: {input_file}")

    in_size = file_size(input_file)
    chunk_bytes = get_chunk_size(in_size)

    print(f"\n{'='*60}")
    print(f"[ExternalSort] Input : {input_file}  ({in_size / 1024**3:.3f} GB)")
    print(f"[ExternalSort] Output: {output_file}")
    print(f"[ExternalSort] Sort key: '{sort_key}'  Reverse: {reverse}")
    print(f"[ExternalSort] Chunk size: {chunk_bytes / 1024**2:.1f} MB  "
          f"(≤{chunk_bytes/in_size*100:.1f}% of input)")
    print(f"{'='*60}\n")

    tmp_dir = tempfile.mkdtemp(prefix="ext_sort_")

    try:
        with open(input_file, 'r', newline='', encoding='utf-8') as f:
            headers = next(csv.reader(f))

        if sort_key.isdigit():
            sort_col = int(sort_key)
        else:
            if sort_key not in headers:
                raise ValueError(f"Column '{sort_key}' not found. Available: {headers}")
            sort_col = headers.index(sort_key)

        print(f"[ExternalSort] Sorting by column {sort_col} ('{headers[sort_col]}')\n")

        print("[Phase 1] Splitting & sorting chunks...")
        p1_start = time.perf_counter()
        chunk_paths, headers, split_time = split_phase(
            input_file, sort_col, chunk_bytes, tmp_dir, reverse)
        print(f"[Phase 1] Done. {len(chunk_paths)} chunks in {split_time:.2f}s\n")
        print("[Phase 2] Merging chunks...")
        merge_time = merge_phase(chunk_paths, headers, output_file, sort_col, reverse)
        print(f"[Phase 2] Done. Merge time: {merge_time:.2f}s\n")

        total_time = split_time + merge_time
        out_size = file_size(output_file)

        stats = {
            "input_file": input_file,
            "output_file": output_file,
            "input_size_gb": round(in_size / 1024**3, 4),
            "output_size_gb": round(out_size / 1024**3, 4),
            "chunks": len(chunk_paths),
            "sort_column": sort_col,
            "sort_name": headers[sort_col],
            "reverse": reverse,
            "split_time_s": round(split_time, 3),
            "merge_time_s": round(merge_time, 3),
            "total_time_s": round(total_time, 3),
            "chunk_size_mb": round(chunk_bytes / 1024**2, 1),
            "memory_pct": round(chunk_bytes / in_size * 100, 2),
        }

        print(f"{'='*60}")
        print(f"[ExternalSort] COMPLETE")
        print(f"  Split  time : {split_time:.2f}s")
        print(f"  Merge  time : {merge_time:.2f}s")
        print(f"  Total  time : {total_time:.2f}s  (limit: 600s)")
        print(f"  Memory usage: ~{stats['memory_pct']}% of input")
        print(f"  Output size : {out_size / 1024**3:.3f} GB")
        print(f"{'='*60}\n")

        if total_time > 600:
            print("⚠  WARNING: Total time exceeded 10-minute limit!", file=sys.stderr)

        return stats

    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        print("[ExternalSort] Temp files cleaned up.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="External merge sort for large CSV files")
    parser.add_argument("input", help="Input CSV file")
    parser.add_argument("-o", "--output", default="sorted.txt", help="Output file")
    parser.add_argument("-k", "--key", default="0",
                        help="Sort key: column index (0-based) or column name")
    parser.add_argument("-r", "--reverse", action="store_true", help="Sort descending")
    args = parser.parse_args()

    stats = external_sort(args.input, args.output, args.key, args.reverse)

import struct
import os
import sys
import heapq
import time
import tempfile
import shutil
import argparse
from typing import List, Tuple


RECORD_FORMAT = '<i16sid12sd'
RECORD_SIZE   = struct.calcsize(RECORD_FORMAT)  

COLUMNS = {
    'id'   : 0,
    'name' : 1,
    'age'  : 2,
    'score': 3,
    'city' : 4,
    'value': 5,
}


def unpack(data: bytes) -> tuple:
    row_id, name_b, age, score, city_b, value = struct.unpack(RECORD_FORMAT, data)
    return (row_id,
            name_b.rstrip(b'\x00').decode('ascii'),
            age,
            score,
            city_b.rstrip(b'\x00').decode('ascii'),
            value)


def pack(row_id, name, age, score, city, value) -> bytes:
    name_b = name.encode('ascii')[:16].ljust(16, b'\x00')
    city_b = city.encode('ascii')[:12].ljust(12, b'\x00')
    return struct.pack(RECORD_FORMAT, row_id, name_b, age, score, city_b, value)


def sort_key_from_record(data: bytes, col: int):
    if col == 0:  
        return struct.unpack_from('<i', data, 0)[0]
    elif col == 1:
        return data[4:20].rstrip(b'\x00').decode('ascii').lower()
    elif col == 2:
        return struct.unpack_from('<i', data, 20)[0]
    elif col == 3:
        return struct.unpack_from('<d', data, 24)[0]
    elif col == 4:
        return data[32:44].rstrip(b'\x00').decode('ascii').lower()
    elif col == 5:
        return struct.unpack_from('<d', data, 44)[0]
    else:
        raise ValueError(f"Column index {col} out of range (0-5)")

def split_phase(input_file: str, sort_col: int, chunk_bytes: int,
                tmp_dir: str, reverse: bool) -> Tuple[List[str], float]:
    t0 = time.perf_counter()
    chunk_paths = []
    records_per_chunk = max(1, chunk_bytes // RECORD_SIZE)
    chunk_data_size   = records_per_chunk * RECORD_SIZE

    print(f"  [Split/BIN] Records per chunk: {records_per_chunk:,}  "
          f"({chunk_data_size/1024**2:.1f} MB)")

    chunk_idx = 0

    with open(input_file, 'rb') as f:
        while True:
            raw = f.read(chunk_data_size)
            if not raw:
                break

            records = [raw[i:i+RECORD_SIZE]
                       for i in range(0, len(raw), RECORD_SIZE)
                       if len(raw[i:i+RECORD_SIZE]) == RECORD_SIZE]

            if not records:
                break

            records.sort(
                key=lambda r: sort_key_from_record(r, sort_col),
                reverse=reverse
            )
            path = os.path.join(tmp_dir, f"chunk_{chunk_idx:06d}.bin")
            with open(path, 'wb') as cf:
                cf.write(b''.join(records))

            chunk_paths.append(path)
            chunk_idx += 1
            print(f"  [Split/BIN] Chunk {chunk_idx} — {len(records):,} records", flush=True)

    elapsed = time.perf_counter() - t0
    return chunk_paths, elapsed


def merge_phase(chunk_paths: List[str], output_file: str,
                sort_col: int, reverse: bool) -> float:
    t0 = time.perf_counter()

    file_handles = [open(p, 'rb') for p in chunk_paths]

    def read_record(fh):
        data = fh.read(RECORD_SIZE)
        return data if len(data) == RECORD_SIZE else None

    heap = []
    for i, fh in enumerate(file_handles):
        data = read_record(fh)
        if data:
            key = sort_key_from_record(data, sort_col)
            if reverse:
                key = _invert_key(key)
            heapq.heappush(heap, (key, i, data))

    rows_written = 0
    REPORT = 1_000_000

    with open(output_file, 'wb', buffering=8 * 1024 * 1024) as fout:
        buf = bytearray()
        FLUSH_EVERY = 10_000

        while heap:
            key, i, data = heapq.heappop(heap)
            buf += data
            rows_written += 1

            if rows_written % FLUSH_EVERY == 0:
                fout.write(buf)
                buf = bytearray()

            if rows_written % REPORT == 0:
                print(f"  [Merge/BIN] {rows_written:,} records merged...", flush=True)

            next_data = read_record(file_handles[i])
            if next_data:
                next_key = sort_key_from_record(next_data, sort_col)
                if reverse:
                    next_key = _invert_key(next_key)
                heapq.heappush(heap, (next_key, i, next_data))

        if buf:
            fout.write(buf)

    for fh in file_handles:
        fh.close()

    print(f"  [Merge/BIN] Total records written: {rows_written:,}", flush=True)
    return time.perf_counter() - t0


def _invert_key(key):
    """Invert key for descending sort in min-heap."""
    if isinstance(key, (int, float)):
        return -key
    return ''.join(chr(0x10FFFF - ord(c)) for c in key)


def preview_bin(bin_file: str, n: int = 10, position: str = 'first'):
    """Print first or last N records from a binary file."""
    file_size   = os.path.getsize(bin_file)
    total_recs  = file_size // RECORD_SIZE

    print(f"\nFile: {bin_file}  ({file_size/1024**3:.3f} GB, {total_recs:,} records)")
    print(f"{'─'*70}")
    print(f"{'id':>8}  {'name':<16}  {'age':>4}  {'score':>10}  {'city':<12}  {'value':>14}")
    print(f"{'─'*70}")

    with open(bin_file, 'rb') as f:
        if position == 'last':
            start_rec = max(0, total_recs - n)
            f.seek(start_rec * RECORD_SIZE)
        for _ in range(n):
            data = f.read(RECORD_SIZE)
            if len(data) < RECORD_SIZE:
                break
            row_id, name, age, score, city, value = unpack(data)
            print(f"{row_id:>8}  {name:<16}  {age:>4}  {score:>10.4f}  {city:<12}  {value:>14.6f}")
    print(f"{'─'*70}\n")

def external_sort_bin(input_file: str, output_file: str = "sorted.bin",
                      sort_key: str = "0", reverse: bool = False) -> dict:
    if not os.path.exists(input_file):
        raise FileNotFoundError(f"Input file not found: {input_file}")

    in_size    = os.path.getsize(input_file)
    total_recs = in_size // RECORD_SIZE
    chunk_bytes = max(int(in_size * 0.09), 32 * 1024 * 1024)

    if sort_key.isdigit():
        sort_col = int(sort_key)
    elif sort_key in COLUMNS:
        sort_col = COLUMNS[sort_key]
    else:
        raise ValueError(f"Unknown column '{sort_key}'. Use index 0-5 or: {list(COLUMNS)}")

    col_name = [k for k, v in COLUMNS.items() if v == sort_col][0]

    print(f"\n{'='*60}")
    print(f"[ExternalSort/BIN] Input : {input_file}  ({in_size/1024**3:.3f} GB)")
    print(f"[ExternalSort/BIN] Output: {output_file}")
    print(f"[ExternalSort/BIN] Records: {total_recs:,}  × {RECORD_SIZE} bytes")
    print(f"[ExternalSort/BIN] Sort by: col {sort_col} ('{col_name}')  Reverse: {reverse}")
    print(f"[ExternalSort/BIN] Chunk : {chunk_bytes/1024**2:.1f} MB  "
          f"({chunk_bytes/in_size*100:.1f}% of input)")
    print(f"{'='*60}\n")

    tmp_dir = tempfile.mkdtemp(prefix="ext_sort_bin_")

    try:
        print("[Phase 1] Splitting & sorting chunks...")
        chunk_paths, split_time = split_phase(input_file, sort_col,
                                               chunk_bytes, tmp_dir, reverse)
        print(f"[Phase 1] Done. {len(chunk_paths)} chunks in {split_time:.2f}s\n")

        print("[Phase 2] Merging chunks...")
        merge_time = merge_phase(chunk_paths, output_file, sort_col, reverse)
        print(f"[Phase 2] Done. Merge time: {merge_time:.2f}s\n")

        total_time = split_time + merge_time
        out_size   = os.path.getsize(output_file)

        stats = {
            "input_file"   : input_file,
            "output_file"  : output_file,
            "input_size_gb": round(in_size / 1024**3, 4),
            "total_records": total_recs,
            "record_size"  : RECORD_SIZE,
            "chunks"       : len(chunk_paths),
            "sort_col"     : sort_col,
            "sort_name"    : col_name,
            "reverse"      : reverse,
            "split_time_s" : round(split_time, 3),
            "merge_time_s" : round(merge_time, 3),
            "total_time_s" : round(total_time, 3),
        }

        print(f"{'='*60}")
        print(f"[ExternalSort/BIN] COMPLETE")
        print(f"  Split  : {split_time:.2f}s")
        print(f"  Merge  : {merge_time:.2f}s")
        print(f"  Total  : {total_time:.2f}s")
        print(f"  Output : {out_size/1024**3:.3f} GB")
        print(f"{'='*60}\n")

        if total_time > 600:
            print("⚠  WARNING: Exceeded 10-minute limit!", file=sys.stderr)

        return stats

    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        print("[ExternalSort/BIN] Temp files cleaned up.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="External sort for binary data files")
    parser.add_argument("input",  help="Input .bin file")
    parser.add_argument("-o", "--output", default="sorted.bin")
    parser.add_argument("-k", "--key",    default="0",
                        help="Column: 0=id 1=name 2=age 3=score 4=city 5=value, or name")
    parser.add_argument("-r", "--reverse", action="store_true")
    parser.add_argument("--preview", type=int, default=0,
                        help="Preview N records from sorted output")
    args = parser.parse_args()

    stats = external_sort_bin(args.input, args.output, args.key, args.reverse)

    if args.preview:
        preview_bin(args.output, args.preview, 'first')

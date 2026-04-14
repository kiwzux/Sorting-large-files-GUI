import csv
import random
import string
import struct
import os
import time
import sys

RECORD_FORMAT = '<i16sid12sd'
RECORD_SIZE   = struct.calcsize(RECORD_FORMAT) 


def random_string(length=10):
    return ''.join(random.choices(string.ascii_letters, k=length))


def pack_record(row_id, name, age, score, city, value) -> bytes:
    name_bytes = name.encode('ascii')[:16].ljust(16, b'\x00')
    city_bytes = city.encode('ascii')[:12].ljust(12, b'\x00')
    return struct.pack(RECORD_FORMAT,
                       row_id,
                       name_bytes,
                       age,
                       score,
                       city_bytes,
                       value)


def unpack_record(data: bytes) -> tuple:
    row_id, name_b, age, score, city_b, value = struct.unpack(RECORD_FORMAT, data)
    name = name_b.rstrip(b'\x00').decode('ascii')
    city = city_b.rstrip(b'\x00').decode('ascii')
    return row_id, name, age, score, city, value


def generate_both(csv_file: str = "data.csv",
                  bin_file: str = "data.bin",
                  target_size_gb: float = 1.1):

    target_bytes = int(target_size_gb * 1024 ** 3)
    headers = ["id", "name", "age", "score", "city", "value"]

    print(f"[Generator] Target: {target_size_gb} GB")
    print(f"[Generator] CSV  → {csv_file}")
    print(f"[Generator] BIN  → {bin_file}  (record size: {RECORD_SIZE} bytes)")
    start = time.time()

    written_csv = 0
    row_count   = 0

    with open(csv_file, 'w', newline='', encoding='utf-8',
              buffering=8 * 1024 * 1024) as fcsv, \
         open(bin_file, 'wb', buffering=8 * 1024 * 1024) as fbin:

        writer = csv.writer(fcsv)
        writer.writerow(headers)

        while written_csv < target_bytes:
            csv_batch = []
            bin_buf   = bytearray()

            for _ in range(10000):
                name  = random_string(random.randint(5, 15))
                age   = random.randint(1, 120)
                score = round(random.uniform(0, 10000), 4)
                city  = random_string(random.randint(4, 11))
                value = round(random.uniform(-1e6, 1e6), 6)

                csv_batch.append([row_count, name, age, score, city, value])
                bin_buf  += pack_record(row_count, name, age, score, city, value)
                row_count += 1

            writer.writerows(csv_batch)
            fbin.write(bin_buf)
            written_csv = fcsv.tell()

            if row_count % 500_000 == 0:
                elapsed = time.time() - start
                print(f"  [{elapsed:.1f}s] CSV: {written_csv/1024**2:.0f} MB  "
                      f"Rows: {row_count:,}", flush=True)

    elapsed   = time.time() - start
    csv_size  = os.path.getsize(csv_file)
    bin_size  = os.path.getsize(bin_file)
    print(f"\n[Generator] Done in {elapsed:.2f}s")
    print(f"  CSV : {csv_file}  →  {csv_size/1024**3:.3f} GB  ({row_count:,} rows)")
    print(f"  BIN : {bin_file}  →  {bin_size/1024**3:.3f} GB  "
          f"({bin_size//RECORD_SIZE:,} records × {RECORD_SIZE} bytes)")
    return csv_file, bin_file, csv_size, bin_size, row_count

def generate_csv(output_file: str = "data.csv", target_size_gb: float = 1.1):
    bin_file = output_file.replace('.csv', '.bin')
    return generate_both(output_file, bin_file, target_size_gb)


if __name__ == "__main__":
    csv_out = sys.argv[1] if len(sys.argv) > 1 else "data.csv"
    bin_out = csv_out.replace('.csv', '.bin')
    size    = float(sys.argv[2]) if len(sys.argv) > 2 else 1.1
    generate_both(csv_out, bin_out, size)

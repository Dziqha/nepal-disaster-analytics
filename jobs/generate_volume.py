"""Generator dataset volume untuk simulasi skala (1x / 10x / 100x).

Membaca CSV asli sekali, lalu menulis ulang sebanyak `scale` kali dengan kolom
tambahan `replica_id` (0 .. scale-1). Nilai 12 kolom asli TIDAK diubah sama
sekali, sehingga hasil dedup grain `(event_date, district, event_type)` tetap
identik dengan data asli.

Ditulis streaming per baris (bukan load seluruh CSV ke RAM) karena skala 100x
menghasilkan ~1,58 GB / 21 juta baris.
"""

import argparse
import csv
import hashlib
import json
import os
import sys
from pathlib import Path

WORKSPACE = Path(os.environ.get("NEPAL_WORKSPACE", "/workspace"))
DEFAULT_SOURCE = Path(
    os.environ.get(
        "NEPAL_CSV_ORIGINAL",
        WORKSPACE / "Nepal Landslide and Flood Historical Data.csv",
    )
)
DEFAULT_OUTPUT_DIR = WORKSPACE / "data/raw/volume"
METADATA_PATH = WORKSPACE / "output/analytics/volume_generation.json"

BASE_SHA256 = "a7d4ac25da906c372f93ce75be57d830bfb2003a7eadfcc4be7d274dd0015b5a"


def sha256_of(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def count_rows(path):
    with path.open("r", encoding="utf-8", newline="") as handle:
        return max(0, sum(1 for _ in handle) - 1)


def generate(source, output, scale):
    with source.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.reader(handle)
        try:
            header = next(reader)
        except StopIteration:
            raise RuntimeError(f"{source} kosong.")

    if "replica_id" in header:
        raise RuntimeError("CSV sumber sudah memiliki kolom replica_id.")

    output.parent.mkdir(parents=True, exist_ok=True)
    written = 0
    base_rows = None

    # Streaming per replica: file sumber dibaca ulang N kali, bukan dimuat
    # seluruhnya ke RAM. Aman untuk 100x (21 juta baris).
    with output.open("w", encoding="utf-8", newline="") as out_handle:
        writer = csv.writer(out_handle, lineterminator="\n")
        writer.writerow(header + ["replica_id"])
        for replica in range(scale):
            tag = str(replica)
            replica_rows = 0
            with source.open("r", encoding="utf-8", newline="") as handle:
                reader = csv.reader(handle)
                next(reader)  # lewati header
                for row in reader:
                    writer.writerow(row + [tag])
                    replica_rows += 1
            if base_rows is None:
                base_rows = replica_rows
            elif replica_rows != base_rows:
                raise RuntimeError(
                    f"replica {replica} punya {replica_rows} baris, "
                    f"seharusnya {base_rows}"
                )
            written += replica_rows

    if not base_rows:
        raise RuntimeError(f"{source} tidak memiliki baris data.")

    expected = base_rows * scale
    if written != expected:
        raise RuntimeError(f"baris tertulis {written}, seharusnya {expected}")

    return {
        "base_rows": base_rows,
        "base_columns": len(header),
        "scale": scale,
        "rows": written,
        "columns": len(header) + 1,
        "output": str(output),
        "bytes": output.stat().st_size,
    }


def append_metadata(record):
    METADATA_PATH.parent.mkdir(parents=True, exist_ok=True)
    if METADATA_PATH.exists():
        payload = json.loads(METADATA_PATH.read_text(encoding="utf-8"))
    else:
        payload = {"base_source_sha256": BASE_SHA256, "scales": []}
    payload["scales"] = [
        entry for entry in payload.get("scales", []) if entry["scale"] != record["scale"]
    ]
    payload["scales"].append(record)
    payload["scales"].sort(key=lambda entry: entry["scale"])
    METADATA_PATH.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def main():
    parser = argparse.ArgumentParser(description="Generate volume-scaled CSV.")
    parser.add_argument("--scale", type=int, required=True, help="1, 10, atau 100")
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument(
        "--expected-sha256",
        default=BASE_SHA256,
        help="Checksum CSV asli; kosongkan untuk melewati verifikasi.",
    )
    args = parser.parse_args()

    if args.scale < 1:
        raise SystemExit("--scale harus >= 1")
    if not args.source.exists():
        raise SystemExit(f"CSV asli tidak ditemukan: {args.source}")

    if args.expected_sha256:
        actual = sha256_of(args.source)
        if actual != args.expected_sha256:
            raise SystemExit(
                f"Checksum CSV asli tidak sesuai.\nexpected={args.expected_sha256}\nactual={actual}"
            )

    output = args.output or (
        DEFAULT_OUTPUT_DIR / f"nepal_disaster_{args.scale}x.csv"
    )

    print(f"source={args.source}")
    print(f"scale={args.scale}")
    print(f"output={output}")

    record = generate(args.source, output, args.scale)
    record["output_sha256"] = sha256_of(output)

    # Metadata ditulis di dalam container (/workspace). Saat script dijalankan
    # langsung di host tanpa NEPAL_WORKSPACE, path /workspace tidak bisa ditulis
    # sehingga metadata dilewati dengan pesan jelas, bukan crash.
    try:
        append_metadata(record)
        print(f"wrote={METADATA_PATH}")
    except OSError as exc:
        print(f"metadata_skipped={exc}", file=sys.stderr)

    print(f"rows={record['rows']:,}")
    print(f"columns={record['columns']}")
    print(f"bytes={record['bytes']:,}")
    print(f"sha256={record['output_sha256']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

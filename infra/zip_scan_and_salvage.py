"""Scan bucket ZIPs for truncation (missing EOCD) and salvage truncated shards.

A truncated ZIP still contains the local file header and most of the single
DEFLATE stream, so most rows are recoverable: raw-inflate until the stream
dies, trim to the last complete line, and rebuild a valid ZIP in place. The
original is preserved under corrupt/ first.

Usage:
    python3 zip_scan_and_salvage.py scan            # list truncated blobs
    python3 zip_scan_and_salvage.py salvage <name>  # rebuild one blob in place
"""

import sys
import zipfile
import zlib

from google.cloud import storage

BUCKET = storage.Client(project="birdwatch2025").bucket("birdwatch_raw_data")


def scan() -> list[str]:
    bad = []
    n = 0
    for blob in BUCKET.list_blobs():
        if not blob.name.endswith(".zip") or blob.name.startswith(("_temp/", "corrupt/")):
            continue
        n += 1
        tail = blob.download_as_bytes(start=max(0, blob.size - 128))
        if b"PK\x05\x06" not in tail:
            bad.append(blob.name)
            print(f"TRUNCATED: {blob.name} ({blob.size:,} bytes)")
    print(f"Scanned {n} zips, {len(bad)} truncated.")
    return bad


def salvage(name: str) -> None:
    src = BUCKET.blob(name)
    src.reload()

    # Preserve the original before overwriting anything. Always read from the
    # backup afterwards: it stays pristine even if a rebuild attempt has
    # already overwritten the in-place blob, so re-runs are idempotent.
    backup = f"corrupt/{name}.truncated"
    if BUCKET.blob(backup).exists():
        print(f"Backup {backup} already exists — salvaging from it")
    else:
        BUCKET.copy_blob(src, BUCKET, backup)
        print(f"Backed up original to {backup}")

    with BUCKET.blob(backup).open("rb", chunk_size=32 * 1024 * 1024) as f:
        # Parse the local file header (PK\x03\x04) to find the DEFLATE stream
        hdr = f.read(30)
        assert hdr[:4] == b"PK\x03\x04", "no local file header"
        name_len = int.from_bytes(hdr[26:28], "little")
        extra_len = int.from_bytes(hdr[28:30], "little")
        inner_name = f.read(name_len).decode()
        f.read(extra_len)
        print(f"Inner file: {inner_name}; inflating...")

        # Stream: inflate → trim to complete lines → deflate straight into the
        # rebuilt ZIP in GCS. No disk, chunk-sized memory.
        d = zlib.decompressobj(-15)
        rows = 0
        leftover = b""
        total = 0
        dst = BUCKET.blob(name)
        # ignore_flush: zipfile flushes mid-archive while writing the end
        # record, which BlobWriter otherwise rejects.
        with dst.open("wb", chunk_size=8 * 1024 * 1024, ignore_flush=True) as gcs_out:
            with zipfile.ZipFile(gcs_out, "w", zipfile.ZIP_DEFLATED) as zf:
                with zf.open(inner_name, "w", force_zip64=True) as zout:
                    try:
                        while True:
                            chunk = f.read(32 * 1024 * 1024)
                            if not chunk:
                                break
                            data = leftover + d.decompress(chunk)
                            cut = data.rfind(b"\n")
                            if cut == -1:
                                leftover = data
                                continue
                            keep, leftover = data[: cut + 1], data[cut + 1:]
                            rows += keep.count(b"\n")
                            total += len(keep)
                            zout.write(keep)
                    except zlib.error as e:
                        print(f"Stream died (expected for truncation): {e}")
        # leftover = incomplete final line — dropped on purpose
        print(f"Recovered {rows:,} lines ({total:,} bytes); dropped {len(leftover)} tail bytes")
    print(f"Rebuilt gs://birdwatch_raw_data/{name}")

    # Prove the rebuilt zip is valid
    with BUCKET.blob(name).open("rb") as fh, zipfile.ZipFile(fh) as zf:
        print(f"Verify: namelist={zf.namelist()}")


if __name__ == "__main__":
    if sys.argv[1] == "scan":
        scan()
    elif sys.argv[1] == "salvage":
        salvage(sys.argv[2])
    else:
        raise SystemExit(__doc__)

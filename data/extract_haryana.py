"""Cut the 1 GB national Soil Health Card file down to Haryana only.

The India Data Portal "Soil Nutrient Analysis" file covers all of India.
This script reads it one line at a time (so it never loads 1 GB into memory)
and keeps only the rows for one state.

Usage (on your own computer, from the project folder):
    python data/extract_haryana.py  path/to/the_big_file.csv
    python data/extract_haryana.py  path/to/the_big_file.csv  Punjab     # another state

Output: data/raw/soil_haryana.csv  (plus a short summary printed on screen)
"""

import csv
import pathlib
import sys

OUT_DIR = pathlib.Path(__file__).resolve().parent / "raw"


def open_text(path):
    """Government files are sometimes not plain UTF-8; try the common encodings."""
    for encoding in ("utf-8-sig", "latin-1"):
        try:
            f = open(path, newline="", encoding=encoding)
            f.readline()          # test that it can be read
            f.seek(0)
            return f
        except UnicodeDecodeError:
            f.close()
    raise SystemExit("Could not read the file. Is it a .csv file?")


def find_state_column(header):
    """The column whose name contains 'state' (e.g. 'State', 'state_name')."""
    for i, name in enumerate(header):
        if "state" in name.lower():
            return i
    return None


def main():
    if len(sys.argv) < 2:
        raise SystemExit("Usage: python data/extract_haryana.py path/to/big_file.csv [State]")
    big_file = pathlib.Path(sys.argv[1])
    state = sys.argv[2] if len(sys.argv) > 2 else "Haryana"
    out_path = OUT_DIR / f"soil_{state.lower().replace(' ', '_')}.csv"
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    with open_text(big_file) as f_in:
        reader = csv.reader(f_in)
        header = next(reader)
        state_col = find_state_column(header)
        if state_col is None:
            print("No column with 'state' in its name; keeping rows where any cell says", state)

        kept = 0
        total = 0
        with open(out_path, "w", newline="", encoding="utf-8") as f_out:
            writer = csv.writer(f_out)
            writer.writerow(header)
            for row in reader:
                total += 1
                if state_col is not None and state_col < len(row):
                    match = row[state_col].strip().lower() == state.lower()
                else:
                    match = False
                    for cell in row:
                        if cell.strip().lower() == state.lower():
                            match = True
                            break
                if match:
                    writer.writerow(row)
                    kept += 1
                if total % 1_000_000 == 0:
                    print(f"  read {total:,} rows, kept {kept:,} ...")

    size_mb = out_path.stat().st_size / 1e6
    print(f"\nRead {total:,} rows. Kept {kept:,} rows for {state}.")
    print(f"Saved {out_path} ({size_mb:.1f} MB)")
    print("\nColumns in the file:")
    for i, name in enumerate(header):
        print(f"  {i + 1}. {name}")
    print("\nFirst 3 rows for", state)
    with open(out_path, newline="", encoding="utf-8") as f:
        for i, line in enumerate(f):
            if i > 3:
                break
            print("  " + line.rstrip()[:200])


if __name__ == "__main__":
    main()

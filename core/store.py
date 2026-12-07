"""
Small helpers for reading and writing the CSV data files (T09).

Every file is UTF-8 CSV with a header row and "\\n" line endings, matching
the T06 generator. Whole-file writes go to a temporary file first and then
replace the original in one step, so a crash part-way through never leaves
a half-written file. The Decision Log is not written here: only
core/decision_log.py writes it.

Standard-library Python only.
"""

import csv
import os
import re
import unicodedata
from pathlib import Path

from core.decision_log import clean_text
from core.schema import column_names


class StoreError(Exception):
    """Raised when a data file cannot be read or written."""


def read_rows(path):
    """Every row of a CSV file as a dictionary, oldest first."""
    path = Path(path)
    try:
        with open(path, newline="", encoding="utf-8-sig") as f:
            return list(csv.DictReader(f))
    except FileNotFoundError:
        raise StoreError(f"{path.name} is missing")
    except (UnicodeDecodeError, csv.Error) as e:
        raise StoreError(f"{path.name} cannot be read as a UTF-8 CSV file: {e}")


def write_rows(path, rows, file_name=None):
    """Replace a CSV file with these rows, in the dictionary's column order."""
    path = Path(path)
    columns = column_names(file_name or path.name)
    tmp = path.with_name(path.name + ".tmp")
    try:
        with open(tmp, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f, lineterminator="\n")
            writer.writerow(columns)
            for row in rows:
                writer.writerow([row.get(c, "") for c in columns])
        os.replace(tmp, path)
    except PermissionError:
        raise StoreError(f"{path.name} could not be saved. Close it if it is open in "
                         "Excel, then run the command again.")
    except OSError as e:
        raise StoreError(f"{path.name} could not be saved: {e}")


def check_writable(paths):
    """Before writing anything, confirm every file can be opened for writing,
    so a file left open in Excel stops the command before any change is made
    rather than half-way through. Opening for append changes nothing."""
    locked = []
    for path in paths:
        try:
            with open(path, "a", encoding="utf-8"):
                pass
        except OSError:
            locked.append(Path(path).name)
    if locked:
        raise StoreError(f"Cannot write {', '.join(locked)}. Close it if it is open (for example "
                         "in Excel), then run the command again. Nothing was changed.")


def next_id(rows, column, prefix, width):
    """Next ID in a sequence, for example UC-013 after UC-012."""
    numbers = [int(m.group(1)) for r in rows
               if (m := re.fullmatch(re.escape(prefix) + r"([0-9]+)", r.get(column, "")))]
    return f"{prefix}{(max(numbers) + 1 if numbers else 1):0{width}d}"


def safe(text):
    """Free text as one safe, bounded line (same cleaning as the Decision Log),
    with invisible format characters such as zero-width spaces removed."""
    text = unicodedata.normalize("NFKC", "" if text is None else str(text))
    return clean_text("".join(ch for ch in text if unicodedata.category(ch) != "Cf"))

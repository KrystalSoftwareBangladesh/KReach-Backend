"""Reads an uploaded CSV or XLSX file, or pasted text, into rows of text."""
import csv
import io
import zipfile

from openpyxl import load_workbook
from rest_framework.exceptions import ValidationError

MAX_BYTES = 5 * 1024 * 1024
MAX_UNZIPPED_BYTES = 50 * 1024 * 1024
MAX_ROWS = 20000
MAX_COLUMNS = 20


def _fail(message):
    raise ValidationError({"file": [message]})


def _cell(value):
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).strip()


def _collect(rows):
    """Keeps (line number, cells) for rows that hold anything."""
    result = []
    for line, row in enumerate(rows, start=1):
        if line > MAX_ROWS + 1:
            _fail(f"A file can have at most {MAX_ROWS} rows.")
        cells = [_cell(value) for value in row[:MAX_COLUMNS]]
        if any(cells):
            result.append((line, cells))
    return result


def _from_xlsx(content):
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            size = sum(item.file_size for item in archive.infolist())
        if size > MAX_UNZIPPED_BYTES:
            _fail("This workbook is too large.")
        book = load_workbook(
            io.BytesIO(content), read_only=True, data_only=True)
        try:
            return _collect(book.worksheets[0].iter_rows(values_only=True))
        finally:
            book.close()
    except ValidationError:
        raise
    except Exception:
        _fail("This workbook could not be read.")


def _from_text(text):
    first = text.lstrip().split("\n", 1)[0]
    delimiter = max(",;\t", key=first.count)
    try:
        return _collect(csv.reader(io.StringIO(text), delimiter=delimiter))
    except csv.Error:
        _fail("This file could not be read.")


def read_rows(*, file=None, text=""):
    if file is None:
        if len(text) > MAX_BYTES:
            _fail("The text is too long.")
        return _from_text(text)
    if file.size > MAX_BYTES:
        _fail("A file can be at most 5 MB.")
    content = file.read()
    if content.startswith(b"PK"):
        return _from_xlsx(content)
    try:
        return _from_text(content.decode("utf-8-sig"))
    except UnicodeDecodeError:
        _fail("Use an .xlsx file or a CSV file saved as UTF-8.")

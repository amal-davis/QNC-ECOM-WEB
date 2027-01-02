"""Writing the template and the export, and reading a filled file."""

import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.utils.exceptions import InvalidFileException
from openpyxl.worksheet.datavalidation import DataValidation

from catalog.spreadsheet.columns import (
    BY_HEADING,
    BY_KEY,
    CLEAR,
    COLUMNS,
    EXAMPLE_SECOND,
    Column,
    lists,
)

PRODUCTS, GUIDE, LISTS = "Products", "How to fill in", "Lists"
MAX_ROWS = 5000
MAX_BYTES = 20 * 1024 * 1024
MAX_CELL = 32767  # Excel's own limit

FILLS = {
    "Product": "DCE6F1",
    "Sizes": "E4EFDC",
    "Tax and legal": "FBE9D0",
    "Variant": "E8E0F0",
    "Pictures": "F6DEDE",
}
BOLD = Font(bold=True)
WRAP = Alignment(wrap_text=True, vertical="top")

NOTES = [
    "Fill in the Products sheet. This sheet explains it, and nothing here is read by the website.",
    "Use one row for each size or version that has its own price. A product with one version "
    "has one row.",
    "For a product with several rows, write the product's details on its first row. On the others, "
    "write the product code and leave the rest of the product's columns blank, or repeat them.",
    "Headings with a star are always needed. The next table says what a new product needs.",
    f"When you send the file again: a blank cell changes nothing. To empty something, type {CLEAR} "
    "in capital letters. Rows that you leave out stay as they are on the website.",
    "Type values, not formulas. Don't change the headings. You may hide or move columns.",
    "Pictures: JPG or PNG, square, at least 1200 x 1200 pixels, and 2000 x 2000 or more is best. "
    "Send the original files in one folder, not through WhatsApp.",
    "If you don't know something yet, leave it blank. Please don't guess tax codes, rates or "
    "warranties.",
]  # fmt: skip


def heading(column: Column) -> str:
    return f"{column.heading} *" if column.needed == "Always" else column.heading


def write(path: Path, rows: list[dict] | None = None) -> None:
    """A workbook with the three sheets. rows: {column key: value} for the Products sheet, which
    is otherwise blank."""
    book = Workbook()
    book.properties.title = "Product spreadsheet"
    book.properties.creator = "QNC website"
    values = lists()
    _products(book.active, rows or [], values)
    _guide(book.create_sheet(GUIDE))
    _lists(book.create_sheet(LISTS), values)
    book.save(path)


def put(sheet, row: int, number: int, value, text=True):
    """Write one cell. Text stays text, even when it starts with = and looks like a formula."""
    cell = sheet.cell(row, number)
    if value is None or value == "":
        return cell
    if isinstance(value, str) and len(value) > MAX_CELL:
        raise ValueError(f"Row {row}: a text is longer than the {MAX_CELL} letters Excel allows.")
    cell.value = value
    if isinstance(value, str):
        cell.data_type = "s"
        if text:
            cell.number_format = "@"
    cell.alignment = WRAP
    return cell


def _heading_cell(sheet, row, number, column, text):
    cell = sheet.cell(row, number, text)
    cell.font = BOLD
    cell.fill = PatternFill("solid", fgColor=FILLS[column.group])
    cell.alignment = Alignment(wrap_text=True, vertical="center")


def _products(sheet, rows, values):
    sheet.title = PRODUCTS
    last = max(len(rows) + 1000, 2000)
    list_columns = {name: get_column_letter(n) for n, name in enumerate(values, start=1)}
    for number, column in enumerate(COLUMNS, start=1):
        letter = get_column_letter(number)
        _heading_cell(sheet, 1, number, column, heading(column))
        size = sheet.column_dimensions[letter]
        size.width = column.width
        size.alignment = WRAP
        if column.is_text:
            size.number_format = "@"
        if column.choices:
            source = list_columns[column.choices]
            rule = DataValidation(
                type="list",
                formula1=f"{LISTS}!${source}$2:${source}${len(values[column.choices]) + 1}",
                allow_blank=True,
                showErrorMessage=column.strict or column.key in ("gst_rate", "code_type"),
                errorStyle="stop" if column.strict else "warning",
                errorTitle=column.heading,
                error="Choose from the list." if column.strict else "This is not in the list.",
            )
            rule.add(f"{letter}2:{letter}{last}")
            sheet.add_data_validation(rule)
    sheet.row_dimensions[1].height = 48
    sheet.freeze_panes = "C2"  # The code and the name stay in sight.
    for row, data in enumerate(rows, start=2):
        for number, column in enumerate(COLUMNS, start=1):
            put(sheet, row, number, data.get(column.key))


def _guide(sheet):
    for letter, width in zip("ABCD", (30, 18, 70, 46), strict=True):
        sheet.column_dimensions[letter].width = width
    put(sheet, 1, 1, "How to fill in the Products sheet").font = Font(bold=True, size=14)
    sheet["A1"].alignment = Alignment()
    row = 3
    for number, note in enumerate(NOTES, start=1):
        sheet.merge_cells(start_row=row, start_column=1, end_row=row, end_column=4)
        put(sheet, row, 1, f"{number}. {note}")
        sheet.row_dimensions[row].height = 32
        row += 1
    row += 1
    for number, text in enumerate(("Column", "Needed for", "What to write", "Example"), start=1):
        put(sheet, row, number, text).font = BOLD
    for column in COLUMNS:
        row += 1
        _heading_cell(sheet, row, 1, column, heading(column))
        needed = "Every row" if column.needed == "Always" else column.needed or "Optional"
        put(sheet, row, 2, needed)
        put(sheet, row, 3, column.help)
        put(sheet, row, 4, column.example).alignment = Alignment(
            wrap_text=True, vertical="top", horizontal="left"
        )
    row += 2
    put(
        sheet, row, 1,
        "One product filled in, with a second size below it. An example only: the codes, price and "
        "tax details are not real, and the website refuses codes that start with EXAMPLE-.",
    )  # fmt: skip
    sheet.merge_cells(start_row=row, start_column=1, end_row=row, end_column=4)
    sheet.row_dimensions[row].height = 32
    row += 1
    for number, column in enumerate(COLUMNS, start=1):
        _heading_cell(sheet, row, number, column, heading(column))
        put(sheet, row + 1, number, column.example)
        put(sheet, row + 2, number, EXAMPLE_SECOND.get(column.key))
        if number > 4:
            sheet.column_dimensions[get_column_letter(number)].width = 24


def _lists(sheet, values):
    for number, (name, items) in enumerate(values.items(), start=1):
        sheet.cell(1, number, name).font = BOLD
        sheet.column_dimensions[get_column_letter(number)].width = 44 if name == "Category" else 18
        for row, item in enumerate(items, start=2):
            put(sheet, row, number, item)
    sheet.freeze_panes = "A2"


# ---------- Reading ----------


@dataclass
class Row:
    number: int
    cells: dict = field(default_factory=dict)  # {column key: value}, without the blank ones
    bad: dict = field(default_factory=dict)  # {column key: why it can't be read}


@dataclass
class Sheet:
    """The Products sheet as it was typed, or what is wrong with the file."""

    rows: list[Row] = field(default_factory=list)
    letters: dict[str, str] = field(default_factory=dict)  # {column key: "G"}
    problems: list[str] = field(default_factory=list)


def read(path: Path) -> Sheet:
    sheet = Sheet()
    path = Path(path)
    if not path.is_file():
        sheet.problems.append(f"There is no file {path}.")
        return sheet
    if path.stat().st_size > MAX_BYTES:
        sheet.problems.append("The file is larger than 20 MB. Send the pictures separately.")
        return sheet
    try:
        book = load_workbook(path, read_only=True)
    except (InvalidFileException, zipfile.BadZipFile, KeyError, ValueError, OSError):
        sheet.problems.append(
            "This is not an Excel file that can be read. Save it as .xlsx, without a password."
        )
        return sheet
    try:
        name = next((n for n in book.sheetnames if n.strip().casefold() == "products"), None)
        if name is None:
            sheet.problems.append('There is no sheet called "Products".')
            return sheet
        source = book[name]
        source.reset_dimensions()  # Some programs save the wrong size.
        _read_rows(source, sheet)
    finally:
        book.close()
    return sheet


def _read_rows(source, sheet):
    lines = source.iter_rows()
    columns = _read_headings(next(lines, ()), sheet)
    if sheet.problems:
        return
    for cells in lines:
        row = None
        for column, cell in zip(columns, cells, strict=False):
            value = cell.value
            if isinstance(value, str):
                value = value.replace("\r\n", "\n").strip()
            if value is None or value == "":
                continue
            row = row or Row(cell.row)
            if column is None:
                row.bad[""] = "There is something in a column that has no heading."
            elif cell.data_type == "f":
                row.bad[column.key] = "This is a formula. Type the value itself."
            elif cell.data_type == "e":
                row.bad[column.key] = f"Excel shows an error here ({value}). Type the value."
            else:
                row.cells[column.key] = value
        if row:
            sheet.rows.append(row)
            if len(sheet.rows) > MAX_ROWS:
                sheet.problems.append(f"There are more than {MAX_ROWS} rows. Use two files.")
                return
    if not sheet.rows:
        sheet.problems.append("The Products sheet has no rows.")


def _read_headings(cells, sheet) -> list[Column | None]:
    columns = []
    for cell in cells:
        text = " ".join(str(cell.value or "").replace("*", " ").split())
        column = BY_HEADING.get(text.casefold())
        letter = get_column_letter(len(columns) + 1)
        if text and column is None:
            sheet.problems.append(
                f'Column {letter}: "{text}" is not one of the headings. Use the template\'s.'
            )
        elif column and column.key in sheet.letters:
            sheet.problems.append(f'Column {letter}: "{column.heading}" is there twice.')
        elif column:
            sheet.letters[column.key] = letter
        columns.append(column)
    for key in ("code", "sku"):
        if key not in sheet.letters:
            sheet.problems.append(f'The column "{BY_KEY[key].heading}" is missing from row 1.')
    return columns

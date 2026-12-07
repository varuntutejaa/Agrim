"""Excel and CSV monitoring sheets. Only manual cells can become observations."""
import csv
import io
import zipfile
from datetime import datetime

MAX_BYTES = 2_500_000
MAX_ROWS = 1000
FIELDS = (
    "status", "observed_at", "physically_inspected", "depth_cm", "flooded_area_m2", "waterlogging_start", "waterlogging_end",
    "road_access", "drainage_condition", "pumps_deployed", "pumping_start", "pumping_end", "remarks",
)
CHOICES = {
    "status": ("flooded", "not_flooded", "not_inspected"),
    "physically_inspected": ("yes", "no"),
    "road_access": ("clear", "partially_blocked", "completely_blocked"),
    "drainage_condition": ("clear", "silted", "blocked", "overflowing", "no_drainage", "not_inspected"),
}
INPUTS = ("hotspot_id", *FIELDS)


def csv_bytes(rows, columns=None):
    out = io.StringIO()
    columns = columns or list(dict.fromkeys(key for row in rows for key in row))
    writer = csv.DictWriter(out, fieldnames=columns)
    writer.writeheader()
    for row in rows:
        writer.writerow({key: "'" + val if isinstance(val, str) and val.lstrip().startswith(("=", "+", "-", "@")) else val
                         for key, val in row.items()})
    return out.getvalue().encode("utf-8-sig")


def excel_bytes(rows, columns, day, demo=False):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill, Protection
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.datavalidation import DataValidation

    book = Workbook()
    guide = book.active
    guide.title = "Instructions"
    for line in [
        "Agrim Field Data Collection" + (" — practice sheet" if demo else ""), f"Monitoring date (IST): {day}",
        "Complete only the manual inspection columns. Leave uninspected locations blank unless recording a missed inspection.",
        "Enter times in IST (YYYY-MM-DD HH:MM) or include an explicit timezone offset.",
        "Depth is in centimetres, area in square metres, pumps a whole count. Attach photos in Agrim after importing.",
        "Use More inspections for repeat visits. Each hotspot and observation timestamp must be unique.",
        "Automatically collected readings apply to the reference time shown. Agrim matches the actual time after upload.",
        "Model results are hidden by default in Excel. Record ground conditions before reviewing model results.",
    ]:
        guide.append([line])
    guide.column_dimensions["A"].width = 116
    daily = book.create_sheet("Daily Register")
    extra = book.create_sheet("More inspections")
    extra_keys = (*INPUTS, "is_demo") if demo else INPUTS
    extra_rows = [{"is_demo": True} if demo else {}] * 155
    for sheet, keys, records in ((daily, columns, rows), (extra, extra_keys, extra_rows)):
        sheet.append(keys)
        for record in records:
            sheet.append([record.get(key) for key in keys])
        sheet.freeze_panes = "C2" if sheet == daily else "B2"
        sheet.auto_filter.ref = sheet.dimensions
        for col, key in enumerate(keys, 1):
            letter = get_column_letter(col)
            sheet.column_dimensions[letter].width = 42 if key in ("name", "remarks", "waterlogging_cause_clean") else min(32, max(17, len(key) + 1))
            if key.startswith("replay_") or key.startswith("advance_") and key.endswith(
                ("_warning", "_warning_level", "_risk_score", "_hazard_index", "_anomaly_pct_vs_2023_25")
            ):
                sheet.column_dimensions[letter].hidden = True
            header = sheet.cell(1, col)
            header.fill = PatternFill("solid", fgColor="356657" if key in FIELDS or (key == "hotspot_id" and sheet == extra) else "27342F")
            header.font = Font(bold=True, color="FFFFFF")
            header.alignment = Alignment(wrap_text=True)
            if key in CHOICES:
                rule = DataValidation(type="list", formula1='"' + ",".join(CHOICES[key]) + '"', allow_blank=True)
                rule.showErrorMessage = True
                rule.error = "Choose one of the listed values."
                sheet.add_data_validation(rule)
                rule.add(f"{letter}2:{letter}{sheet.max_row}")
            for row_number in range(2, sheet.max_row + 1):
                cell = sheet.cell(row_number, col)
                if isinstance(cell.value, str):
                    cell.data_type = "s"
                if key in FIELDS or (key == "hotspot_id" and sheet == extra):
                    cell.protection = Protection(locked=False)
        sheet.protection.sheet = True
        sheet.protection.formatColumns = False
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def parse_sheet(data, kind, allow_demo=False):
    if kind == "csv":
        reader = csv.reader(io.StringIO(data.decode("utf-8-sig")))
        sheets = [("CSV", reader)]
        return parse_rows(sheets, allow_demo)
    from openpyxl import load_workbook
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        entries = archive.infolist()
        if len(entries) > 100 or sum(z.file_size for z in entries) > 22_000_000:
            raise ValueError("The Excel workbook is too large when unpacked.")
    book = load_workbook(io.BytesIO(data), read_only=True, data_only=False, keep_links=False)
    try:
        return parse_rows([(name, book[name].values) for name in ("Daily Register", "More inspections") if name in book.sheetnames], allow_demo)
    finally:
        book.close()


def parse_rows(sheets, allow_demo):
    output = []
    count = 0
    if not sheets:
        raise ValueError("The workbook must include a Daily Register or More inspections sheet.")
    for name, rows in sheets:
        header = [str(cell or "").strip() for cell in next(rows, ())]
        if not set(INPUTS).issubset(header) or len(header) != len(set(header)):
            raise ValueError(f"{name} must use the columns in the downloaded monitoring sheet.")
        if not allow_demo and "is_demo" in header:
            raise ValueError("Practice sheets can only be imported in the demo workspace.")
        column = {key: header.index(key) for key in INPUTS}
        for line, cells in enumerate(rows, 2):
            count += 1
            if count > MAX_ROWS:
                raise ValueError(f"The upload may contain up to {MAX_ROWS} rows.")
            entry = {}
            for key, index in column.items():
                value = cells[index] if index < len(cells) else None
                if value is not None and str(value).strip():
                    if isinstance(value, datetime):
                        value = value.isoformat()
                    if kind_formula(value):
                        raise ValueError(f"{name}, row {line}: formulas are not supported in inspection cells.")
                    entry[key] = str(value).strip() if isinstance(value, str) else value
            if any(key in entry for key in FIELDS):
                output.append((f"{name}, row {line}", entry))
    return output


def kind_formula(value):
    return isinstance(value, str) and value.lstrip().startswith("=")

from __future__ import annotations

import csv
import logging
import os
import re
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from django.conf import settings
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

logger = logging.getLogger(__name__)

_IST = timezone(timedelta(hours=5, minutes=30))
_LOCK = threading.Lock()

SUBMISSION_COLUMNS: tuple[str, ...] = (
    "submitted_at_ist",
    "action",
    "status",
    "provider_reference",
    "customer_name",
    "customer_mobile",
    "service",
    "trip_type",
    "pickup_address",
    "drop_address",
    "pickup_datetime",
    "return_datetime",
    "vehicle_category",
    "package_id",
    "package_name",
    "estimated_fare",
    "passengers",
    "luggage",
    "flight_number",
    "notes",
    "pickup_lat",
    "pickup_lng",
    "drop_lat",
    "drop_lng",
    "partner_code",
    "provider_error",
)

_WRAP_COLUMNS = frozenset({
    "pickup_address",
    "drop_address",
    "package_name",
    "notes",
    "provider_error",
})

_COLUMN_WIDTHS = {
    "submitted_at_ist": 21,
    "action": 10,
    "status": 15,
    "provider_reference": 18,
    "customer_name": 22,
    "customer_mobile": 17,
    "service": 12,
    "trip_type": 15,
    "pickup_address": 34,
    "drop_address": 34,
    "pickup_datetime": 22,
    "return_datetime": 22,
    "vehicle_category": 16,
    "package_id": 12,
    "package_name": 26,
    "estimated_fare": 15,
    "passengers": 12,
    "luggage": 10,
    "flight_number": 14,
    "notes": 44,
    "pickup_lat": 12,
    "pickup_lng": 12,
    "drop_lat": 12,
    "drop_lng": 12,
    "partner_code": 14,
    "provider_error": 34,
}


def _apply_header_and_widths(ws, headers: list[str]) -> None:
    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="16254A", end_color="16254A", fill_type="solid")
    for col_idx, col_name in enumerate(headers, start=1):
        cell = ws.cell(row=1, column=col_idx)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(vertical="center")
        ws.column_dimensions[get_column_letter(col_idx)].width = _COLUMN_WIDTHS.get(col_name, 16)
    ws.freeze_panes = "A2"


def _apply_row_alignment(ws, row_idx: int, headers: list[str]) -> None:
    wrap_align = Alignment(wrap_text=True, vertical="top")
    top_align = Alignment(vertical="top")
    for col_idx, col_name in enumerate(headers, start=1):
        ws.cell(row=row_idx, column=col_idx).alignment = (
            wrap_align if col_name in _WRAP_COLUMNS else top_align
        )


def _create_workbook() -> Workbook:
    wb = Workbook()
    ws = wb.active
    ws.title = "Submissions"
    headers = list(SUBMISSION_COLUMNS)
    ws.append(headers)
    _apply_header_and_widths(ws, headers)
    return wb


def _read_headers(ws) -> list[str]:
    headers = [str(cell.value).strip() if cell.value is not None else "" for cell in ws[1]]
    while headers and headers[-1] == "":
        headers.pop()
    return headers


def _ensure_schema(ws) -> list[str]:
    """Ensure the header row contains all SUBMISSION_COLUMNS without shifting values."""
    existing_headers = _read_headers(ws)
    target_headers = list(SUBMISSION_COLUMNS)
    for col_name in existing_headers:
        if col_name and col_name not in target_headers:
            target_headers.append(col_name)

    if existing_headers == target_headers:
        _apply_header_and_widths(ws, target_headers)
        return target_headers

    remapped_rows: list[list[Any]] = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        if not any(v is not None and v != "" for v in row):
            continue
        row_map = {
            existing_headers[idx]: (row[idx] if idx < len(row) else "")
            for idx in range(len(existing_headers))
            if existing_headers[idx]
        }
        remapped_rows.append([row_map.get(col_name, "") for col_name in target_headers])

    ws.delete_rows(1, ws.max_row)
    ws.append(target_headers)
    for values in remapped_rows:
        ws.append(values)

    _apply_header_and_widths(ws, target_headers)
    for row_idx in range(2, ws.max_row + 1):
        _apply_row_alignment(ws, row_idx, target_headers)
    return target_headers


_SAFE_PHONE_RE = re.compile(r"^\+\d[\d\s\-()]{6,19}$")


def _sanitize_cell(value: Any) -> Any:
    if value is None:
        return ""
    if isinstance(value, (int, float, bool)):
        return value
    text = str(value)
    # Keep normal international phone numbers clean; neutralize formula-like input.
    if text and text[0] in ("=", "+", "-", "@") and not _SAFE_PHONE_RE.match(text):
        return f"'{text}"
    return text


def _append_fallback_csv(excel_path: Path, headers: list[str], values: list[Any]) -> None:
    csv_path = excel_path.with_suffix(".fallback.csv")
    write_header = not csv_path.exists()
    with csv_path.open("a", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        if write_header:
            writer.writerow(headers)
        writer.writerow(values)


def append_submission(data: dict[str, Any]) -> tuple[bool, str | None]:
    """Append a single booking/enquiry submission row to the configured Excel file.

    Returns `(saved_to_xlsx, error_message)`. Never raises on locked Excel files.
    """
    excel_path = Path(settings.SUBMISSIONS_EXCEL_PATH)
    record = dict(data)
    record.setdefault("submitted_at_ist", datetime.now(_IST).strftime("%Y-%m-%d %H:%M:%S"))
    default_headers = list(SUBMISSION_COLUMNS)
    default_values = [_sanitize_cell(record.get(col, "")) for col in default_headers]

    with _LOCK:
        excel_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            if excel_path.exists():
                wb = load_workbook(excel_path)
                ws = wb.active
                headers = _ensure_schema(ws)
            else:
                wb = _create_workbook()
                ws = wb.active
                headers = default_headers

            values = [_sanitize_cell(record.get(col, "")) for col in headers]
            ws.append(values)
            _apply_row_alignment(ws, ws.max_row, headers)

            tmp_path = excel_path.with_suffix(".tmp.xlsx")
            wb.save(tmp_path)
            os.replace(tmp_path, excel_path)
            return True, None
        except PermissionError:
            logger.warning("Excel file is locked (%s); appending to fallback CSV.", excel_path)
            try:
                _append_fallback_csv(excel_path, default_headers, default_values)
            except OSError as csv_exc:
                logger.error("Fallback CSV write failed: %s", csv_exc)
            return False, "Excel file is open or locked; saved backup to CSV."
        except Exception as exc:  # noqa: BLE001
            logger.exception("Failed to append submission to Excel (%s): %s", excel_path, exc)
            return False, str(exc)

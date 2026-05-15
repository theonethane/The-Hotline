from __future__ import annotations

import json
import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from typing import Callable, Optional

import openpyxl

from database_paths import LOCAL_SHEETS_DB as LOCAL_SHEETS_DB_PATH


SHEET_NAME = "CONTROL Master Sheet"
KEEPALIVES_TAB = "Keepalives"
PENDING_THREAD_CLAIMS_TAB = "Pending Thread Claims"
CHARACTER_LIST_TAB = "Character List"

_LOCK = RLock()


def _resolve_base_dir() -> Path:
    candidates = [
        Path(r"C:\Control Bot"),
        Path(r"C:\ControlBot"),
        Path(__file__).resolve().parent,
    ]
    for candidate in candidates:
        if (candidate / "CONTROL Master Sheet.xlsx").exists():
            return candidate
    return Path(__file__).resolve().parent


BASE_DIR = _resolve_base_dir()
MASTER_WORKBOOK_PATH = BASE_DIR / "CONTROL Master Sheet.xlsx"
LOCAL_SHEETS_DB = Path(LOCAL_SHEETS_DB_PATH)
KEEPALIVE_HEADERS = ["Thread ID", "User ID", "Guild ID", "Timestamp", "Action"]
PENDING_CLAIMS_HEADERS = [
    "Message ID",
    "Guild ID",
    "Requester ID",
    "Claim Thread ID",
    "Character Names JSON",
    "Story Arc",
    "Total Words",
    "Status",
    "Reviewer ID",
]

DEFAULT_DYNAMIC_HEADERS: dict[str, list[str]] = {
    KEEPALIVES_TAB: list(KEEPALIVE_HEADERS),
    PENDING_THREAD_CLAIMS_TAB: list(PENDING_CLAIMS_HEADERS),
}

_A1_RE = re.compile(r"^([A-Za-z]+)(\d+)$")


@dataclass
class LocalCell:
    value: str


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _normalize_text(value: object) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _trim_row(values: list[object]) -> list[str]:
    row = ["" if value is None else str(value) for value in values]
    while row and row[-1] == "":
        row.pop()
    return row


def _column_to_index(column_text: str) -> int:
    value = 0
    for char in str(column_text or "").strip().upper():
        if not ("A" <= char <= "Z"):
            raise ValueError(f"Invalid column reference: {column_text!r}")
        value = (value * 26) + (ord(char) - 64)
    return value


def _index_to_column(index: int) -> str:
    target = max(1, int(index or 1))
    value = ""
    while target > 0:
        target, remainder = divmod(target - 1, 26)
        value = chr(65 + remainder) + value
    return value


def _parse_a1_reference(reference: str) -> tuple[int, int]:
    match = _A1_RE.match(str(reference or "").strip())
    if not match:
        raise ValueError(f"Invalid A1 reference: {reference!r}")
    column_text, row_text = match.groups()
    return int(row_text), _column_to_index(column_text)


def _parse_range(range_name: str) -> tuple[int, int, int, int]:
    text = str(range_name or "").strip()
    if ":" not in text:
        row, col = _parse_a1_reference(text)
        return row, col, row, col
    start_text, end_text = text.split(":", 1)
    start_row, start_col = _parse_a1_reference(start_text)
    end_row, end_col = _parse_a1_reference(end_text)
    return start_row, start_col, end_row, end_col


def _ensure_dynamic_db() -> None:
    LOCAL_SHEETS_DB.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(LOCAL_SHEETS_DB) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS local_worksheets (
                title TEXT PRIMARY KEY,
                headers_json TEXT NOT NULL DEFAULT '[]',
                rows_json TEXT NOT NULL DEFAULT '[]',
                updated_at TEXT NOT NULL DEFAULT ''
            )
            """
        )
        conn.commit()


def _normalize_dynamic_rows(headers: list[str], rows: list[list[str]]) -> list[list[str]]:
    normalized_headers = [str(value or "") for value in list(headers or [])]
    width = len(normalized_headers)
    normalized_rows: list[list[str]] = []
    for raw_row in list(rows or []):
        row = [str(value or "") for value in list(raw_row or [])]
        if width:
            if len(row) < width:
                row += [""] * (width - len(row))
            elif len(row) > width:
                row = row[:width]
        normalized_rows.append(row)
    return normalized_rows


def _load_dynamic_sheet_state(title: str) -> tuple[list[str], list[list[str]]]:
    normalized_title = str(title or "").strip()
    _ensure_dynamic_db()
    with sqlite3.connect(LOCAL_SHEETS_DB) as conn:
        row = conn.execute(
            "SELECT headers_json, rows_json FROM local_worksheets WHERE title = ? LIMIT 1",
            (normalized_title,),
        ).fetchone()
    if row is None:
        headers = list(DEFAULT_DYNAMIC_HEADERS.get(normalized_title, []))
        rows: list[list[str]] = []
        if headers:
            _save_dynamic_sheet_state(normalized_title, headers, rows)
        return headers, rows
    try:
        headers = [str(value or "") for value in json.loads(str(row[0] or "[]"))]
    except Exception:
        headers = list(DEFAULT_DYNAMIC_HEADERS.get(normalized_title, []))
    try:
        raw_rows = json.loads(str(row[1] or "[]"))
    except Exception:
        raw_rows = []
    rows = _normalize_dynamic_rows(headers, raw_rows if isinstance(raw_rows, list) else [])
    return headers, rows


def _save_dynamic_sheet_state(title: str, headers: list[str], rows: list[list[str]]) -> None:
    normalized_title = str(title or "").strip()
    normalized_headers = [str(value or "") for value in list(headers or [])]
    normalized_rows = _normalize_dynamic_rows(normalized_headers, rows)
    _ensure_dynamic_db()
    with sqlite3.connect(LOCAL_SHEETS_DB) as conn:
        conn.execute(
            """
            INSERT INTO local_worksheets (title, headers_json, rows_json, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(title) DO UPDATE SET
                headers_json = excluded.headers_json,
                rows_json = excluded.rows_json,
                updated_at = excluded.updated_at
            """,
            (
                normalized_title,
                json.dumps(normalized_headers, ensure_ascii=False),
                json.dumps(normalized_rows, ensure_ascii=False),
                _now(),
            ),
        )
        conn.commit()


def _dynamic_sheet_exists(title: str) -> bool:
    normalized_title = str(title or "").strip()
    if normalized_title in DEFAULT_DYNAMIC_HEADERS:
        return True
    _ensure_dynamic_db()
    with sqlite3.connect(LOCAL_SHEETS_DB) as conn:
        row = conn.execute(
            "SELECT 1 FROM local_worksheets WHERE title = ? LIMIT 1",
            (normalized_title,),
        ).fetchone()
    return row is not None


def _master_sheet_names() -> list[str]:
    if not MASTER_WORKBOOK_PATH.exists():
        return []
    workbook = openpyxl.load_workbook(MASTER_WORKBOOK_PATH, read_only=True, data_only=True)
    try:
        return list(workbook.sheetnames)
    finally:
        workbook.close()


def _master_sheet_exists(title: str) -> bool:
    return str(title or "").strip() in set(_master_sheet_names())


def _read_master_sheet_values(title: str) -> list[list[str]]:
    if not MASTER_WORKBOOK_PATH.exists():
        raise FileNotFoundError(f"Workbook not found: {MASTER_WORKBOOK_PATH}")
    workbook = openpyxl.load_workbook(MASTER_WORKBOOK_PATH, read_only=True, data_only=True)
    try:
        worksheet = workbook[str(title or "").strip()]
        values: list[list[str]] = []
        for row in worksheet.iter_rows(values_only=True):
            values.append(_trim_row(list(row or [])))
        while values and not any(str(value).strip() for value in values[-1]):
            values.pop()
        return values
    finally:
        workbook.close()


def _mutate_master_sheet(title: str, mutator: Callable[[object], None]) -> None:
    if not MASTER_WORKBOOK_PATH.exists():
        raise FileNotFoundError(f"Workbook not found: {MASTER_WORKBOOK_PATH}")
    workbook = openpyxl.load_workbook(MASTER_WORKBOOK_PATH, data_only=False)
    try:
        worksheet = workbook[str(title or "").strip()]
        mutator(worksheet)
        workbook.save(MASTER_WORKBOOK_PATH)
    finally:
        workbook.close()


def _record_list_to_row_map(records: list[dict], headers: list[str]) -> list[list[str]]:
    mapped: list[list[str]] = []
    for record in list(records or []):
        mapped.append([str(record.get(header, "") or "") for header in headers])
    return mapped


class BaseWorksheetProxy:
    def batch_update(self, payload: list[dict], value_input_option: str | None = None):
        for entry in list(payload or []):
            range_name = str((entry or {}).get("range", "")).strip()
            values = list((entry or {}).get("values") or [])
            if range_name:
                self.update(range_name, values, value_input_option=value_input_option)


class DynamicWorksheetProxy(BaseWorksheetProxy):
    def __init__(self, title: str):
        self.title = str(title or "").strip()

    def _state(self) -> tuple[list[str], list[list[str]]]:
        with _LOCK:
            return _load_dynamic_sheet_state(self.title)

    def _save(self, headers: list[str], rows: list[list[str]]) -> None:
        with _LOCK:
            _save_dynamic_sheet_state(self.title, headers, rows)

    def get_all_values(self) -> list[list[str]]:
        headers, rows = self._state()
        if not headers:
            return []
        return [list(headers)] + [list(row) for row in rows]

    def row_values(self, index: int) -> list[str]:
        values = self.get_all_values()
        target = int(index or 0)
        if target <= 0 or target > len(values):
            return []
        return list(values[target - 1])

    def get_all_records(self) -> list[dict]:
        headers, rows = self._state()
        if not headers:
            return []
        records: list[dict] = []
        for row in rows:
            records.append(
                {
                    header: (str(row[idx]) if idx < len(row) else "")
                    for idx, header in enumerate(headers)
                    if str(header).strip()
                }
            )
        return records

    def acell(self, reference: str, value_render_option: str | None = None) -> LocalCell:
        row_index, column_index = _parse_a1_reference(reference)
        row = self.row_values(row_index)
        value = row[column_index - 1] if column_index - 1 < len(row) else ""
        return LocalCell(value)

    def clear(self) -> None:
        self._save([], [])

    def append_row(self, row_values: list[object], value_input_option: str | None = None):
        headers, rows = self._state()
        row = [str(value or "") for value in list(row_values or [])]
        if not headers:
            headers = row
            rows = []
        else:
            if len(row) < len(headers):
                row += [""] * (len(headers) - len(row))
            elif len(row) > len(headers):
                row = row[:len(headers)]
            rows.append(row)
        self._save(headers, rows)

    def delete_rows(self, row_index: int):
        headers, rows = self._state()
        target = int(row_index or 0)
        if target <= 0:
            return
        if target == 1:
            self._save([], [])
            return
        data_index = target - 2
        if 0 <= data_index < len(rows):
            rows.pop(data_index)
            self._save(headers, rows)

    def update_cell(self, row_index: int, column_index: int, value: object):
        row_start = int(row_index or 0)
        col_start = int(column_index or 0)
        if row_start <= 0 or col_start <= 0:
            return
        self.update(
            f"{_index_to_column(col_start)}{row_start}",
            [[str(value or "")]],
            value_input_option="USER_ENTERED",
        )

    def update(self, range_name: str, values: list[list[object]], value_input_option: str | None = None):
        start_row, start_col, end_row, end_col = _parse_range(range_name)
        headers, rows = self._state()
        grid: list[list[str]] = []
        if headers:
            grid.append(list(headers))
            grid.extend([list(row) for row in rows])
        source_rows = [[str(cell or "") for cell in list(row or [])] for row in list(values or [])]
        required_rows = max(len(grid), end_row)
        required_cols = max((max((len(row) for row in grid), default=0), end_col))
        while len(grid) < required_rows:
            grid.append([""] * required_cols)
        for row in grid:
            if len(row) < required_cols:
                row += [""] * (required_cols - len(row))
        for row_offset, source_row in enumerate(source_rows):
            target_row_index = start_row - 1 + row_offset
            if target_row_index >= len(grid):
                grid.append([""] * required_cols)
            for col_offset, cell_value in enumerate(source_row):
                target_col_index = start_col - 1 + col_offset
                if target_col_index >= len(grid[target_row_index]):
                    grid[target_row_index] += [""] * (target_col_index + 1 - len(grid[target_row_index]))
                grid[target_row_index][target_col_index] = str(cell_value or "")
        next_headers = _trim_row(grid[0]) if grid else []
        next_rows = [list(row[:len(next_headers)]) if next_headers else [] for row in grid[1:]] if len(grid) > 1 else []
        while next_rows and not any(str(value).strip() for value in next_rows[-1]):
            next_rows.pop()
        self._save(next_headers, next_rows)


class WorkbookWorksheetProxy(BaseWorksheetProxy):
    def __init__(self, title: str):
        self.title = str(title or "").strip()

    def get_all_values(self) -> list[list[str]]:
        with _LOCK:
            return _read_master_sheet_values(self.title)

    def row_values(self, index: int) -> list[str]:
        values = self.get_all_values()
        target = int(index or 0)
        if target <= 0 or target > len(values):
            return []
        return list(values[target - 1])

    def get_all_records(self) -> list[dict]:
        values = self.get_all_values()
        if not values:
            return []
        headers = [str(value or "") for value in list(values[0] or [])]
        records: list[dict] = []
        for row in values[1:]:
            records.append(
                {
                    header: (str(row[idx]) if idx < len(row) else "")
                    for idx, header in enumerate(headers)
                    if str(header).strip()
                }
            )
        return records

    def acell(self, reference: str, value_render_option: str | None = None) -> LocalCell:
        row_index, column_index = _parse_a1_reference(reference)
        row = self.row_values(row_index)
        value = row[column_index - 1] if column_index - 1 < len(row) else ""
        return LocalCell(value)

    def clear(self):
        def _mutate(worksheet):
            if worksheet.max_row:
                worksheet.delete_rows(1, worksheet.max_row)
        with _LOCK:
            _mutate_master_sheet(self.title, _mutate)

    def append_row(self, row_values: list[object], value_input_option: str | None = None):
        values = [str(value or "") for value in list(row_values or [])]
        def _mutate(worksheet):
            worksheet.append(values)
        with _LOCK:
            _mutate_master_sheet(self.title, _mutate)

    def delete_rows(self, row_index: int):
        target = int(row_index or 0)
        if target <= 0:
            return
        def _mutate(worksheet):
            worksheet.delete_rows(target, 1)
        with _LOCK:
            _mutate_master_sheet(self.title, _mutate)

    def update_cell(self, row_index: int, column_index: int, value: object):
        target_row = int(row_index or 0)
        target_col = int(column_index or 0)
        if target_row <= 0 or target_col <= 0:
            return
        def _mutate(worksheet):
            worksheet.cell(row=target_row, column=target_col, value=str(value or ""))
        with _LOCK:
            _mutate_master_sheet(self.title, _mutate)

    def update(self, range_name: str, values: list[list[object]], value_input_option: str | None = None):
        start_row, start_col, _end_row, _end_col = _parse_range(range_name)
        source_rows = [[str(cell or "") for cell in list(row or [])] for row in list(values or [])]
        def _mutate(worksheet):
            for row_offset, source_row in enumerate(source_rows):
                for col_offset, cell_value in enumerate(source_row):
                    worksheet.cell(row=start_row + row_offset, column=start_col + col_offset, value=cell_value)
        with _LOCK:
            _mutate_master_sheet(self.title, _mutate)


class CharacterListWorksheetProxy(BaseWorksheetProxy):
    @staticmethod
    def _headers() -> list[str]:
        from character_storage import CHARACTER_HEADERS
        return list(CHARACTER_HEADERS)

    @staticmethod
    def _records() -> list[dict]:
        from character_storage import list_character_records
        return [dict(record) for record in list_character_records()]

    def get_all_values(self) -> list[list[str]]:
        headers = self._headers()
        rows = _record_list_to_row_map(self._records(), headers)
        return [headers] + rows

    def row_values(self, index: int) -> list[str]:
        values = self.get_all_values()
        target = int(index or 0)
        if target <= 0 or target > len(values):
            return []
        return list(values[target - 1])

    def get_all_records(self) -> list[dict]:
        return self._records()

    def acell(self, reference: str, value_render_option: str | None = None) -> LocalCell:
        row_index, column_index = _parse_a1_reference(reference)
        row = self.row_values(row_index)
        value = row[column_index - 1] if column_index - 1 < len(row) else ""
        return LocalCell(value)

    def clear(self):
        from character_storage import delete_character_record
        for record in list(self._records()):
            name = str(record.get("Name", "")).strip()
            if name:
                delete_character_record(name, delete_sheet=False)

    def append_row(self, row_values: list[object], value_input_option: str | None = None):
        from character_storage import upsert_character_record
        headers = self._headers()
        payload = {
            header: (str(row_values[idx]).strip() if idx < len(row_values) else "")
            for idx, header in enumerate(headers)
        }
        upsert_character_record(payload)

    def delete_rows(self, row_index: int):
        target = int(row_index or 0)
        if target <= 1:
            return
        row = self.row_values(target)
        if len(row) < 2:
            return
        from character_storage import delete_character_record
        delete_character_record(str(row[1]).strip(), delete_sheet=False)

    def update_cell(self, row_index: int, column_index: int, value: object):
        target_row = int(row_index or 0)
        target_col = int(column_index or 0)
        if target_row <= 1 or target_col <= 0:
            return
        values = self.get_all_values()
        if target_row > len(values):
            return
        row = list(values[target_row - 1])
        headers = self._headers()
        if target_col > len(headers):
            return
        if len(row) < len(headers):
            row += [""] * (len(headers) - len(row))
        row[target_col - 1] = str(value or "")
        self.update(
            f"A{target_row}:{_index_to_column(len(headers))}{target_row}",
            [row[:len(headers)]],
            value_input_option="USER_ENTERED",
        )

    def update(self, range_name: str, values: list[list[object]], value_input_option: str | None = None):
        from character_storage import get_character_record, upsert_character_record
        start_row, start_col, _end_row, _end_col = _parse_range(range_name)
        if start_row <= 1:
            return
        headers = self._headers()
        current_values = self.get_all_values()
        source_rows = [[str(cell or "") for cell in list(row or [])] for row in list(values or [])]
        for row_offset, source_row in enumerate(source_rows):
            target_row = start_row + row_offset
            if target_row >= len(current_values) + 1:
                continue
            existing_row = list(current_values[target_row - 1]) if target_row - 1 < len(current_values) else []
            if len(existing_row) < len(headers):
                existing_row += [""] * (len(headers) - len(existing_row))
            existing_name = str(existing_row[1]).strip() if len(existing_row) > 1 else ""
            base_record = dict(get_character_record(existing_name) or {})
            if not base_record and existing_name:
                base_record["Name"] = existing_name
            for col_offset, cell_value in enumerate(source_row):
                target_col = start_col + col_offset
                if 1 <= target_col <= len(headers):
                    header = headers[target_col - 1]
                    base_record[header] = str(cell_value or "")
            upsert_character_record(base_record)


class LocalMasterWorkbookProxy:
    def worksheet(self, title: str):
        normalized_title = str(title or "").strip()
        if normalized_title == CHARACTER_LIST_TAB:
            return CharacterListWorksheetProxy()
        if _master_sheet_exists(normalized_title):
            return WorkbookWorksheetProxy(normalized_title)
        if _dynamic_sheet_exists(normalized_title):
            return DynamicWorksheetProxy(normalized_title)
        raise KeyError(f"Worksheet not found: {normalized_title}")

    def add_worksheet(self, *, title: str, rows: int = 0, cols: int = 0):
        normalized_title = str(title or "").strip()
        headers = list(DEFAULT_DYNAMIC_HEADERS.get(normalized_title, []))
        _save_dynamic_sheet_state(normalized_title, headers, [])
        return DynamicWorksheetProxy(normalized_title)


class LocalFirstSheetsClient:
    def __init__(self, google_client_factory: Optional[Callable[[], object]] = None):
        self._google_client_factory = google_client_factory
        self._google_client = None
        self._master_workbook = LocalMasterWorkbookProxy()

    def _get_google_client(self):
        if self._google_client is None:
            if self._google_client_factory is None:
                raise RuntimeError("Google Sheets client is not configured.")
            self._google_client = self._google_client_factory()
        return self._google_client

    def open(self, workbook_name: str):
        target = str(workbook_name or "").strip()
        if not target or target.casefold() == SHEET_NAME.casefold():
            return self._master_workbook
        return self._get_google_client().open(workbook_name)

    def open_by_url(self, url: str):
        return self._get_google_client().open_by_url(url)

    def open_by_key(self, key: str):
        return self._get_google_client().open_by_key(key)


def build_local_first_client(google_client_factory: Optional[Callable[[], object]] = None) -> LocalFirstSheetsClient:
    return LocalFirstSheetsClient(google_client_factory=google_client_factory)

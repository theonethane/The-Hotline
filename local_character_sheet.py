from __future__ import annotations

from typing import Optional

from character_storage import (
    CHARACTER_HEADERS,
    delete_character_record,
    get_character_record,
    list_character_records,
    upsert_character_record,
)


def _sorted_records() -> list[dict]:
    records = list_character_records()
    records.sort(key=lambda row: str(row.get("Name", "")).strip().casefold())
    return records


def _record_for_row(row_number: int) -> Optional[dict]:
    records = _sorted_records()
    index = int(row_number or 0) - 2
    if index < 0 or index >= len(records):
        return None
    return dict(records[index])


def _column_letter_to_number(column_text: str) -> int:
    value = 0
    for char in str(column_text or "").strip().upper():
        if not ("A" <= char <= "Z"):
            continue
        value = (value * 26) + (ord(char) - 64)
    return value


class LocalCharacterListWorksheet:
    def row_values(self, row_number: int) -> list[str]:
        if int(row_number or 0) == 1:
            return list(CHARACTER_HEADERS)
        record = _record_for_row(int(row_number or 0))
        if not record:
            return []
        return [str(record.get(header, "")).strip() for header in CHARACTER_HEADERS]

    def get_all_records(self) -> list[dict]:
        return [dict(row) for row in _sorted_records()]

    def get_all_values(self) -> list[list[str]]:
        values = [list(CHARACTER_HEADERS)]
        for record in _sorted_records():
            values.append([str(record.get(header, "")).strip() for header in CHARACTER_HEADERS])
        return values

    def update(self, range_name: str, values: list[list[str]], value_input_option: str = "USER_ENTERED"):
        del value_input_option
        text = str(range_name or "").strip()
        if ":" in text:
            start_ref, _end_ref = text.split(":", 1)
        else:
            start_ref = text
        column_text = "".join(ch for ch in start_ref if ch.isalpha())
        row_text = "".join(ch for ch in start_ref if ch.isdigit())
        if not row_text:
            return
        row_number = int(row_text)
        if row_number <= 1:
            return
        record = _record_for_row(row_number)
        if not record:
            return
        row_values = list(values[0] if values else [])
        start_col = _column_letter_to_number(column_text or "A")
        updated = dict(record)
        for offset, raw_value in enumerate(row_values):
            column_index = start_col + offset - 1
            if 0 <= column_index < len(CHARACTER_HEADERS):
                updated[CHARACTER_HEADERS[column_index]] = str(raw_value or "").strip()
        upsert_character_record(updated)

    def update_cell(self, row_number: int, column_number: int, value: object):
        record = _record_for_row(int(row_number or 0))
        if not record:
            return
        column_index = int(column_number or 0) - 1
        if column_index < 0 or column_index >= len(CHARACTER_HEADERS):
            return
        updated = dict(record)
        updated[CHARACTER_HEADERS[column_index]] = str(value or "").strip()
        upsert_character_record(updated)

    def batch_update(self, payload: list[dict], value_input_option: str = "USER_ENTERED"):
        del value_input_option
        for entry in list(payload or []):
            range_name = str((entry or {}).get("range", "")).strip()
            values = list((entry or {}).get("values") or [])
            if range_name:
                self.update(range_name, values)

    def append_row(self, row_values: list[object], value_input_option: str = "USER_ENTERED"):
        del value_input_option
        record = {}
        for index, header in enumerate(CHARACTER_HEADERS):
            record[header] = str(row_values[index] or "").strip() if index < len(row_values) else ""
        upsert_character_record(record)

    def delete_rows(self, row_number: int):
        record = _record_for_row(int(row_number or 0))
        if not record:
            return
        delete_character_record(str(record.get("Name", "")).strip(), str(record.get("Character ID", "")).strip())


character_sheet = LocalCharacterListWorksheet()

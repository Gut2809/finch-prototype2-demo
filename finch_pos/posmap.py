"""POS reports in ANY column layout: read an Excel/CSV file, suggest which column is which, let a person correct it, then build the same
PosReport that the Soba House parser (finch.pos.read_hourly_sales) produces. Nothing here invents values:

  - a field that is not mapped stays missing (NaN) and every summary says it is not available;
  - rows whose date cannot be read are listed, not silently dropped;
  - if the file has one row per bill (not per hour), rows are added up per hour and FINCH says so.
"""
from __future__ import annotations

import csv
import io
import json
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from finch_pos.pos import ALIASES, PAYMENT_NAMES, PosReport

# fields FINCH can use. 'date_hour' is required, and at least one of net/gross.
FIELDS = {"date_hour": "Date and time (or hour)", "net": "Net sales", "gross": "Gross sales (before discount)", "discount": "Discount",
          "bills": "Number of bills / tickets", "customers": "Number of customers (people)"}
NUMERIC = ["net", "gross", "discount", "bills", "customers"]
EXTRA_ALIASES = {
    "date_hour": ["time", "datetime", "date time", "date/time", "hour", "period", "business hour", "bill time", "order time", "เน€เธงเธฅเธฒ"],
    "net": ["net amount", "net total", "total net", "sales net", "total sales", "sales", "revenue", "amount", "total", "เธฃเธงเธกเธชเธธเธ—เธเธด"],
    "gross": ["gross amount", "gross total", "subtotal", "sub total", "total before discount"],
    "discount": ["disc", "disc.", "discount amount", "total discount"],
    "bills": ["tickets", "orders", "bill count", "no. of bills", "receipts", "transactions", "checks", "bills count"],
    "customers": ["pax", "guests", "covers", "persons", "people", "no. of guests", "customer count", "heads"],
}
DATE_FORMATS = ["%d/%m/%Y %H:%M", "%d/%m/%Y %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S", "%d-%m-%Y %H:%M", "%d/%m/%Y", "%Y-%m-%d",
                "%m/%d/%Y %H:%M", "%H:%M", "%H:%M:%S"]


class PosMapError(ValueError):
    """The file or the mapping cannot be used; the message says what to fix."""


# ---------------------------------------------------------------- reading
def load_raw(path) -> list:
    """First sheet of an .xlsx, or a .csv, as a list of rows (lists). Raises PosMapError for other types."""
    p = Path(path)
    ext = p.suffix.lower()
    if ext == ".xlsx":
        import openpyxl
        wb = openpyxl.load_workbook(p, data_only=True, read_only=True)
        rows = [list(r) for r in wb.worksheets[0].iter_rows(values_only=True)]
        wb.close()
    elif ext in (".csv", ".txt"):
        raw = p.read_bytes()
        for enc in ("utf-8-sig", "cp874", "latin-1"):                      # Thai Windows exports are often cp874
            try:
                text = raw.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        try:
            dialect = csv.Sniffer().sniff(text[:4000], delimiters=",;\t|")
        except csv.Error:
            dialect = csv.excel
        rows = [list(r) for r in csv.reader(io.StringIO(text), dialect)]
    elif ext == ".xls":
        raise PosMapError("Old .xls files are not supported. In Excel choose Save As > .xlsx (or .csv) and import that file.")
    else:
        raise PosMapError(f"'{ext or p.name}' is not a supported POS file. Use .xlsx or .csv.")
    rows = [r for r in rows if any(c not in (None, "") for c in r)]
    if len(rows) < 2:
        raise PosMapError("The file has no data rows.")
    return rows


def _norm(v) -> str:
    return str(v).strip().lower() if v is not None else ""


def _is_number(v) -> bool:
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return True
    try:
        float(str(v).replace(",", "").strip())
        return str(v).strip() != ""
    except ValueError:
        return False


def guess_header_row(rows: list) -> int:
    """The first row that looks like column titles: mostly text, followed by a row containing numbers; alias matches weigh most."""
    known = {a.lower() for names in list(ALIASES.values()) + list(EXTRA_ALIASES.values()) for a in names}
    best, best_score = 0, -1.0
    for i, r in enumerate(rows[:30]):
        cells = [c for c in r if c not in (None, "")]
        if len(cells) < 2:
            continue
        text = sum(1 for c in cells if isinstance(c, str) and not _is_number(c))
        score = 2.0 * sum(1 for c in cells if _norm(c) in known) + text / len(cells)
        nxt = rows[i + 1] if i + 1 < len(rows) else []
        if not any(_is_number(c) for c in nxt):
            score -= 1.5
        if score > best_score:
            best, best_score = i, score
    return best


def suggest_mapping(header: list) -> dict:
    """{'columns': {field: index}, 'payments': {name: index}} by matching header texts (Thai or English). Always only a SUGGESTION."""
    cols, used = {}, set()
    for field in ["date_hour", "net", "gross", "discount", "bills", "customers"]:
        names = [n.lower() for n in ALIASES.get(field, []) + EXTRA_ALIASES.get(field, [])]
        for j, h in enumerate(header):
            if j not in used and _norm(h) in names:
                cols[field] = j
                used.add(j)
                break
    pay = {}
    after = max(cols.get("net", -1), cols.get("gross", -1))
    for j, h in enumerate(header):
        if j > after >= 0 and j not in used and h not in (None, ""):
            pay[PAYMENT_NAMES.get(str(h).strip(), str(h).strip())] = j
    return {"columns": cols, "payments": pay}


# ---------------------------------------------------------------- building a report
def _parse_dt(v, dayfirst: bool):
    if isinstance(v, datetime):
        return v
    if isinstance(v, (int, float)) and not isinstance(v, bool) and 20000 < v < 80000:          # an Excel serial date
        return datetime(1899, 12, 30) + pd.Timedelta(days=float(v))
    s = str(v).strip()
    fmts = DATE_FORMATS if dayfirst else [f for f in DATE_FORMATS if not f.startswith("%d/")] + [f for f in DATE_FORMATS if f.startswith("%d/")]
    for f in fmts:
        try:
            return datetime.strptime(s, f)
        except ValueError:
            continue
    return None


def validate_mapping(mapping: dict, ncols: int):
    cols = mapping.get("columns", {})
    if "date_hour" not in cols:
        raise PosMapError("Choose the column with the date and time (or hour). FINCH cannot place sales in time without it.")
    if "net" not in cols and "gross" not in cols:
        raise PosMapError("Choose at least one sales column (Net sales or Gross sales).")
    idx = list(cols.values()) + list(mapping.get("payments", {}).values())
    if len(set(idx)) != len(idx):
        raise PosMapError("The same column is used for two different things. Each column can have one meaning.")
    if any(not (0 <= int(i) < ncols) for i in idx):
        raise PosMapError("A chosen column does not exist in this file.")


def build_report(rows: list, mapping: dict, file_name: str = "") -> PosReport:
    """mapping = {'header_row': int, 'columns': {...}, 'payments': {...}, 'dayfirst': bool, 'bills_from_rows': bool}."""
    h = int(mapping.get("header_row", 0))
    width = max(len(r) for r in rows)
    validate_mapping(mapping, width)
    cols, pay = mapping["columns"], mapping.get("payments", {})
    dayfirst, notes = bool(mapping.get("dayfirst", True)), []
    recs, bad_dates, bad_numbers, totals = [], 0, 0, None
    for r in rows[h + 1:]:
        r = list(r) + [None] * (width - len(r))
        raw_t = r[cols["date_hour"]]
        d = {}
        for k in NUMERIC:
            if k in cols:
                v = r[cols[k]]
                if v in (None, ""):
                    d[k] = np.nan
                elif _is_number(v):
                    d[k] = float(str(v).replace(",", "")) if not isinstance(v, (int, float)) else float(v)
                else:
                    d[k] = np.nan
                    bad_numbers += 1
            else:
                d[k] = np.nan
        for n, j in pay.items():
            v = r[j]
            d[f"pay:{n}"] = float(str(v).replace(",", "")) if _is_number(v) else np.nan
        if raw_t in (None, ""):
            totals = totals or d                                              # a totals row has no date
            continue
        t = _parse_dt(raw_t, dayfirst)
        if t is None:
            bad_dates += 1
            continue
        d["hour"] = t
        recs.append(d)
    if not recs:
        raise PosMapError("No row has a readable date/time in the chosen column. Check the date column and the day/month order.")
    if bad_dates:
        notes.append(f"{bad_dates} row(s) were skipped because their date/time could not be read.")
    if bad_numbers:
        notes.append(f"{bad_numbers} cell(s) were not numbers and were left empty.")
    df = pd.DataFrame(recs)
    df["hour"] = pd.to_datetime(df["hour"]).dt.floor("h")
    value_cols = [c for c in df.columns if c != "hour"]
    counts = df.groupby("hour").size()
    if (counts > 1).any():                                                    # one row per bill/order -> add up per hour
        agg = df.groupby("hour")[value_cols].sum(min_count=1).reset_index()
        notes.append(f"The file has several rows per hour (it looks like one row per bill or order), so FINCH added them up per hour "
                     f"({len(df)} rows into {len(agg)} hours).")
        if mapping.get("bills_from_rows") and "bills" not in cols:
            agg["bills"] = agg["hour"].map(counts).astype(float)
            notes.append("Bills = the number of rows in each hour (an assumption you chose; the file has no bill-count column).")
        df = agg
    df = df.sort_values("hour").reset_index(drop=True)
    available = [k for k in NUMERIC if k in cols or (k == "bills" and mapping.get("bills_from_rows") and len(counts) and (counts > 1).any())]
    for k in NUMERIC:
        if k not in df:
            df[k] = np.nan
    meta = {"title": file_name, "file": file_name, "available": available, "mapped": True}
    rep = PosReport(df, ({**{k: totals.get(k) for k in NUMERIC}, "payments": {n: totals.get(f"pay:{n}", 0.0) for n in pay}} if totals else None),
                    list(pay), meta, notes)
    return rep


def save_mapping(report_path, mapping: dict) -> Path:
    p = Path(str(report_path) + ".mapping.json")
    p.write_text(json.dumps(mapping, indent=1), encoding="utf-8")
    return p


def load_mapping(report_path) -> dict | None:
    p = Path(str(report_path) + ".mapping.json")
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None


def read_with_mapping(path) -> PosReport:
    m = load_mapping(path)
    if m is None:
        raise PosMapError("This report has no saved column mapping yet.")
    return build_report(load_raw(path), m, Path(path).name)


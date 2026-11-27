"""Read the POS 'hourly sales' Excel report (local only) and produce factual summaries and review pointers.

What this is NOT: it is not fraud detection, it does not know which employee did what, and with a single day of data it
cannot learn what a 'normal' hour looks like. Flags are review pointers ("worth a look"), never evidence of wrongdoing.

Layout handled (as exported by the restaurant's POS): a title block, a header row, one unlabeled totals row and one row per
hour. Headers are matched by Thai or English names, not by column position, so a re-ordered export still works.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import pandas as pd

# canonical name -> accepted header texts (case-insensitive). Anything numeric after 'net' that is not listed = a payment method.
ALIASES = {
    "date_hour": ["วันที่", "date", "hour"],
    "name": ["ชื่อ", "name", "store"],
    "bills": ["จำนวน", "count", "bills", "tickets"],
    "customers": ["จำนวนคน", "guests", "customers", "pax"],
    "gross": ["ยอดรวม", "gross", "gross sales"],
    "discount": ["ส่วนลด", "discount", "discounts"],
    "service_charge": ["service_ค่าธรรมเนียม_sc", "service charge", "service"],
    "vat_ex": ["vat_ex"],
    "vat_sv": ["vat_sv"],
    "other_charges": ["ค่าใช้จ่ายอื่น", "other charges"],
    "delivery_fee": ["ค่าธรรมเนียมการจัดส่ง", "delivery fee"],
    "rounding": ["ปัดเศษ", "rounding"],
    "net": ["ยอดสุทธิ", "net", "net sales"],
}
PAYMENT_NAMES = {"เงินสด": "Cash", "โอนเงิน": "Bank transfer"}       # Thai payment headers -> English; others keep their own name
MONEY = ["gross", "discount", "service_charge", "vat_ex", "vat_sv", "other_charges", "delivery_fee", "rounding", "net"]
COUNTS = ["bills", "customers"]

FIELD_HELP = {
    "bills": "Count (column 'จำนวน'). Assumed to be the number of bills/tickets - please confirm with the POS provider.",
    "customers": "Number of people (column 'จำนวนคน').",
    "gross": "Gross total before discount (column 'ยอดรวม').",
    "discount": "Discounts (column 'ส่วนลด').",
    "net": "Net total (column 'ยอดสุทธิ'). Exact accounting definition not stated in the file.",
    "service_charge": "Service charge.", "vat_ex": "VAT (exclusive).", "vat_sv": "VAT (service).",
    "other_charges": "Other charges.", "delivery_fee": "Delivery fee.", "rounding": "Rounding adjustment.",
}


@dataclass
class PosReport:
    hours: pd.DataFrame                    # one row per hour, sorted by time
    totals: dict | None                    # the report's own totals row (None if absent)
    payment_columns: list
    meta: dict
    notes: list = field(default_factory=list)


@dataclass
class Check:
    name: str
    ok: bool | None            # None = not applicable
    detail: str
    kind: str = "verified"     # verified (arithmetic on the file) | hypothesis (depends on a definition we do not know)


@dataclass
class Flag:
    hour: str
    code: str
    text: str


def _canon(header) -> str | None:
    h = str(header).strip().lower()
    for key, names in ALIASES.items():
        if h in [n.lower() for n in names]:
            return key
    return None


def _num(v) -> float:
    if v is None or v == "":
        return 0.0
    if isinstance(v, (int, float)):
        return float(v)
    return float(str(v).replace(",", "").strip())


def _parse_dt(v):
    if isinstance(v, datetime):
        return v
    s = str(v).strip()
    for f in ("%d/%m/%Y %H:%M", "%d/%m/%Y %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(s, f)
        except ValueError:
            pass
    raise ValueError(f"cannot read date/hour: {s!r}")


def read_hourly_sales(path) -> PosReport:
    import openpyxl
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    ws = wb.worksheets[0]
    rows = [list(r) for r in ws.iter_rows(values_only=True)]
    wb.close()
    hdr_i = next((i for i, r in enumerate(rows) if any(_canon(c) == "net" for c in r if c is not None)
                  and any(_canon(c) == "date_hour" for c in r if c is not None)), None)
    if hdr_i is None:
        raise ValueError("This does not look like an hourly sales report: no header row with date and net total was found.")
    header = rows[hdr_i]
    cols = {}
    pay = {}
    net_idx = next(j for j, c in enumerate(header) if _canon(c) == "net")
    for j, c in enumerate(header):
        if c is None:
            continue
        k = _canon(c)
        if k:
            cols[k] = j
        elif j > net_idx:
            pay[PAYMENT_NAMES.get(str(c).strip(), str(c).strip())] = j
    missing = [k for k in ("date_hour", "net", "customers", "gross", "discount") if k not in cols]
    if missing:
        raise ValueError(f"Missing expected column(s): {missing}")
    meta = {"title": str(rows[0][0]) if rows and rows[0] and rows[0][0] else "", "file": Path(path).name}
    text = " ".join(str(c) for r in rows[:hdr_i] for c in r if c)
    m = re.search(r"(\d{2}/\d{2}/\d{4})\s*-\s*(\d{2}/\d{2}/\d{4})", text)
    if m:
        meta["date_from"], meta["date_to"] = m.group(1), m.group(2)
    m = re.search(r"(?:UTC|GMT)\s*([+-]\d{2}:\d{2})", text)
    if m:
        meta["utc_offset"] = m.group(1)

    def rec(r):
        d = {k: (_num(r[j]) if k not in ("date_hour", "name") else r[j]) for k, j in cols.items() if j < len(r)}
        d["payments"] = {n: _num(r[j]) if j < len(r) else 0.0 for n, j in pay.items()}
        return d
    totals, hour_rows, notes = None, [], []
    for r in rows[hdr_i + 1:]:
        if all(c is None or c == "" for c in r):
            continue
        d = rec(r)
        if d.get("date_hour") in (None, ""):
            totals = totals or d
            continue
        d["hour"] = _parse_dt(d["date_hour"])
        hour_rows.append(d)
    if not hour_rows:
        raise ValueError("No hourly rows found.")
    if [h["hour"] for h in hour_rows] != sorted(h["hour"] for h in hour_rows):
        notes.append("Rows in the file were not in time order; FINCH sorted them by hour.")
    hour_rows.sort(key=lambda h: h["hour"])
    df = pd.DataFrame([{**{k: v for k, v in h.items() if k != "payments"}, **{f"pay:{n}": v for n, v in h["payments"].items()}}
                       for h in hour_rows])
    return PosReport(df, totals, list(pay), meta, notes)


# ---------------------------------------------------------------- checks
def validate(rep: PosReport, tol: float = 0.01) -> list:
    df, out = rep.hours, []
    out.append(Check("Hour rows read", True, f"{len(df)} hourly rows ({df.hour.min():%H:%M} to {df.hour.max():%H:%M})."))
    days = df.hour.dt.date.nunique()
    out.append(Check("Single day", days == 1, f"{days} calendar day(s) in the file."
                     + ("" if days == 1 else " FINCH's summaries assume one day.")))
    span = pd.date_range(df.hour.min(), df.hour.max(), freq="h")
    gone = [f"{h:%H:%M}" for h in span if h not in set(df.hour)]
    out.append(Check("No missing hours inside the opening span", not gone,
                     "All hours present." if not gone else "No row for: " + ", ".join(gone)))
    if rep.totals:
        bad = []
        for k in MONEY + COUNTS:
            if k in rep.totals and k in df:
                if abs(float(df[k].sum()) - rep.totals[k]) > max(tol, 1e-6 * abs(rep.totals[k])):
                    bad.append(k)
        for n in rep.payment_columns:
            if abs(float(df[f"pay:{n}"].sum()) - rep.totals["payments"].get(n, 0.0)) > tol:
                bad.append("pay:" + n)
        out.append(Check("Totals row equals the sum of the hourly rows", not bad,
                         "Every column matches." if not bad else "Different in: " + ", ".join(bad)))
    else:
        out.append(Check("Totals row equals the sum of the hourly rows", None, "No totals row in this file."))
    if rep.payment_columns and df.net.notna().any():
        pay = df[[f"pay:{n}" for n in rep.payment_columns]].sum(axis=1)
        diff = (pay - df.net).abs()
        out.append(Check("Payments add up to net total (per hour)", bool((diff <= 1.0).all()),
                         f"Largest hourly difference {diff.max():.2f}. Depends on how this POS defines 'net' and payment columns.",
                         "hypothesis"))
    if all(df[k].notna().any() for k in ("gross", "discount", "net")):
        d2 = (df.gross - df.discount - df.net).abs()
        out.append(Check("Gross - discount = net (per hour)", bool((d2 <= 1.0).all()),
                         f"Largest hourly difference {d2.max():.2f}. Service charge, VAT and rounding may explain differences.", "hypothesis"))
    return out


def flags(rep: PosReport, high_discount_share: float = 0.15) -> list:
    """Factual review pointers. They are NOT findings of error or misconduct."""
    out = []
    for _, r in rep.hours.iterrows():
        h = f"{r.hour:%H:%M}"
        if r.net == 0:
            out.append(Flag(h, "zero_net", f"{h}: net sales are zero in this hour (possibly a quiet hour or a reporting gap)."))
        if r.net < 0:
            out.append(Flag(h, "negative_net", f"{h}: net sales are negative (refunds or adjustments may be included)."))
        if r.gross > 0 and r.discount / r.gross >= high_discount_share:
            out.append(Flag(h, "high_discount", f"{h}: discounts are {100 * r.discount / r.gross:.0f}% of gross sales "
                                                f"(review pointer at {100 * high_discount_share:.0f}%; not evidence of a problem)."))
        if r.bills > 0 and r.customers == 0:
            out.append(Flag(h, "bills_no_customers", f"{h}: bills recorded but the number of people is zero."))
        if r.customers > 0 and r.bills == 0:
            out.append(Flag(h, "customers_no_bills", f"{h}: people recorded but no bills."))
    return out


def unusual_hours(rep: PosReport, high: float = 2.0, spend_ratio: float = 1.5) -> list:
    """Hours that stand out from the OTHER hours of the same report. Needs at least 6 hours (fewer cannot show what is usual).
    These are pointers to look at, never findings: a busy lunch hour or a promotion explains most of them."""
    df = rep.hours
    if len(df) < 6:
        return []
    out = []
    base = "net" if df.net.notna().any() else "gross"
    med = df[base].median()
    if med and med > 0:
        for _, r in df.iterrows():
            if r[base] >= high * med:
                out.append(Flag(f"{r.hour:%H:%M}", "sales_high", f"{r.hour:%H:%M}: sales are {r[base] / med:.1f} times the typical hour of this report "
                                                                  "(a busy period; check staffing and table availability)."))
    if df.customers.notna().any() and df.net.notna().any():
        spc = (df.net / df.customers.where(df.customers > 0)).dropna()
        if len(spc) >= 6:
            m = spc.median()
            for i, v in spc.items():
                h = f"{df.loc[i, 'hour']:%H:%M}"
                if m > 0 and v >= spend_ratio * m:
                    out.append(Flag(h, "spend_high", f"{h}: sales per customer are {v / m:.1f} times the typical hour (large groups or high-priced orders?)."))
                elif m > 0 and v <= m / spend_ratio:
                    out.append(Flag(h, "spend_low", f"{h}: sales per customer are only {v / m:.1f} times the typical hour (discounts, small orders or a counting difference?)."))
    return out


def summarize(rep: PosReport) -> dict:
    """Totals and peaks. A figure the report does not contain is None (never 0): callers must say 'not available'.
    Reports from the Soba House parser have every column; reports built with finch.posmap list what was mapped in meta['available']."""
    df = rep.hours
    av = rep.meta.get("available")

    def tot(k):
        return float(df[k].sum()) if (av is None or k in av) and k in df and df[k].notna().any() else None
    net, gross, disc, cust, bills = tot("net"), tot("gross"), tot("discount"), tot("customers"), tot("bills")
    basis = "net" if net is not None else "gross"                               # which sales column the peak uses
    peak = df.loc[df[basis].idxmax()]
    peak_c = df.loc[df.customers.idxmax()] if cust is not None else None
    sales = net if net is not None else gross
    return {"net_total": net, "gross_total": gross, "discount_total": disc, "customers_total": cust, "bills_total": bills,
            "sales_basis": basis, "sales_total": sales,
            "net_per_customer": net / cust if net is not None and cust else None, "net_per_bill": net / bills if net is not None and bills else None,
            "discount_share": disc / gross if disc is not None and gross else None,
            "peak_sales_hour": f"{peak.hour:%H:%M}", "peak_sales_net": float(peak[basis]),
            "peak_customers_hour": f"{peak_c.hour:%H:%M}" if peak_c is not None else None,
            "peak_customers": float(peak_c.customers) if peak_c is not None else None,
            "first_hour": f"{df.hour.min():%H:%M}", "last_hour": f"{df.hour.max():%H:%M}", "n_hours": int(len(df)),
            "date": f"{df.hour.min():%d %b %Y}", "days": int(df.hour.dt.date.nunique()),
            "missing": [k for k in ("net", "gross", "discount", "customers", "bills") if tot(k) is None]}

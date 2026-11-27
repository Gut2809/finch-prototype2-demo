"""Upload & Analyze (online): a REAL analysis of a sales report (POS) the visitor uploads. ASCII-only source.

Uses the same parser and calculations as the local Windows FINCH (finch_pos/, copied from it). Nothing is simulated.
Privacy handling:
  * Access code required (st.secrets['UPLOAD_ACCESS_CODE'] or env FINCH_UPLOAD_CODE). With no code configured the page stays closed.
  * The file is written to a temporary folder only long enough to be read, then deleted at once; the app never saves, logs or commits uploads.
  * The parsed table lives only in this browser session's memory on the hosting server; 'Clear my data' or closing the tab ends it.
  * The hosting provider (Streamlit Community Cloud) still receives the file in transit and processes it in its servers; the page says so.
CCTV recordings are NOT accepted here: video analysis needs a much larger backend than this free hosting.
"""
import hmac
import os
import tempfile
from pathlib import Path

import pandas as pd
import streamlit as st

from finch_pos import bullets, pos as posmod, posmap

MAX_MB = 5
MAX_ROWS = 20000
NONE = "(not in this file)"
SESSION_KEYS = ("up_rows", "up_name", "up_ok_mapping", "up_report")


def _code():
    try:
        c = st.secrets.get("UPLOAD_ACCESS_CODE")
    except Exception:
        c = None
    return c or os.environ.get("FINCH_UPLOAD_CODE")


def _clear():
    for k in list(st.session_state):
        if k.startswith("up_") or k.startswith("upm_"):
            st.session_state.pop(k, None)


def _gate():
    code = _code()
    if not code:
        st.warning("**Uploads are switched off on this website.** The site owner has not set an access code, so no file can be sent here. "
                   "(This is deliberate: uploads stay closed until access control is configured.)")
        return False
    if st.session_state.get("up_authed"):
        return True
    entered = st.text_input("Access code", type="password", key="up_code_input",
                            help="Given to you by the FINCH team. It exists so that only invited people can send files to this site.")
    if entered:
        if hmac.compare_digest(entered.encode(), str(code).encode()):
            st.session_state["up_authed"] = True
            st.rerun()
        st.error("That code is not correct.")
    return False


def _read(upload):
    """Write to a temporary folder, read the rows, delete the file immediately."""
    if upload.size > MAX_MB * 1024 * 1024:
        raise posmap.PosMapError(f"The file is {upload.size / 1e6:.1f} MB; this site accepts up to {MAX_MB} MB. Use the local Windows version for bigger files.")
    suffix = Path(upload.name).suffix.lower()
    if suffix not in (".xlsx", ".csv"):
        raise posmap.PosMapError("Only .xlsx and .csv sales reports are accepted.")
    with tempfile.TemporaryDirectory(prefix="finch_up_") as d:
        p = Path(d) / ("report" + suffix)
        p.write_bytes(upload.getbuffer())
        rows = posmap.load_raw(p)
    if len(rows) > MAX_ROWS:
        raise posmap.PosMapError(f"The file has {len(rows):,} rows; this site accepts up to {MAX_ROWS:,}.")
    return rows


def _mapping_ui(rows):
    st.markdown("#### Match this report's columns")
    guess_h = posmap.guess_header_row(rows)
    h = int(st.number_input("Row that holds the column titles (1 = first row)", 1, min(30, len(rows)), guess_h + 1, key="upm_h")) - 1
    st.markdown("**Preview of the file** (first rows, as read)")
    st.dataframe(pd.DataFrame([[("" if c is None else str(c)) for c in r] for r in rows[:10]]), hide_index=True, width="stretch")
    header = rows[h]
    opts = [NONE] + [f"column {j + 1}: {c}" for j, c in enumerate(header) if c not in (None, "")]
    idx_of = {o: int(o.split(":")[0].split()[1]) - 1 for o in opts[1:]}
    sug = posmap.suggest_mapping(header)
    cols = sug.get("columns", {})
    pick = {}
    cc = st.columns(3)
    for n, (field, label) in enumerate(posmap.FIELDS.items()):
        cur = next((o for o in opts[1:] if idx_of[o] == cols.get(field)), NONE)
        pick[field] = cc[n % 3].selectbox(label + (" *required*" if field == "date_hour" else ""), opts, index=opts.index(cur), key=f"upm_{field}")
    pay_default = [o for o in opts[1:] if idx_of[o] in set(sug.get("payments", {}).values())]
    pays = st.multiselect("Payment method columns (optional)", opts[1:], default=pay_default, key="upm_pay")
    dayfirst = st.checkbox("Dates are written day/month/year (for example 01/11/2026 = 1 November)", value=True, key="upm_df")
    from_rows = st.checkbox("The file has one row per bill: count the rows as bills (an assumption you choose)", value=False, key="upm_br")
    mapping = {"header_row": h, "columns": {k: idx_of[v] for k, v in pick.items() if v != NONE},
               "payments": {str(header[idx_of[o]]).strip(): idx_of[o] for o in pays}, "dayfirst": dayfirst, "bills_from_rows": from_rows}
    if st.button("Analyse this report", type="primary", key="up_go"):
        try:
            st.session_state["up_report"] = posmap.build_report(rows, mapping, st.session_state.get("up_name", ""))
        except posmap.PosMapError as ex:
            st.session_state.pop("up_report", None)
            st.error(str(ex))


def _insights(rep):
    s = posmod.summarize(rep)
    st.success(f"Analysed {len(rep.hours)} hourly rows from your file.")
    sales_label = "Net sales" if s["sales_basis"] == "net" else "Gross sales"
    na = "not in report"
    k = st.columns(5)
    k[0].metric(sales_label, f"{s['sales_total']:,.0f}")
    k[1].metric("Customers", f"{s['customers_total']:,.0f}" if s["customers_total"] is not None else na)
    k[2].metric("Bills", f"{s['bills_total']:,.0f}" if s["bills_total"] is not None else na)
    k[3].metric("Discounts", f"{abs(s['discount_total']):,.0f}" if s["discount_total"] is not None else na)
    k[4].metric("Busiest hour (sales)", s["peak_sales_hour"])
    span = f"Date {s['date']}" if s["days"] == 1 else f"{s['days']} days from {s['date']}"
    st.caption(f"{span}, hours {s['first_hour']}-{s['last_hour']}. Amounts are as shown in your report (currency not stated).")
    df = rep.hours.copy()
    df["Hour"] = df.hour.dt.strftime("%d %b %H:%M" if s["days"] > 1 else "%H:%M")
    base = "net" if s["sales_basis"] == "net" else "gross"
    charts = [(f"{sales_label} by hour", base, "#7B8FA3")]
    for key, title, col in (("customers", "Customers by hour", "#9AA5B1"), ("bills", "Bills by hour", "#A89F8F"), ("discount", "Discounts by hour", "#8FA3A0")):
        if key not in s["missing"]:
            charts.append((title, key, col))
    for i in range(0, len(charts), 2):
        for col, (title, key, color) in zip(st.columns(2), charts[i:i + 2]):
            col.markdown(f"**{title}**")
            col.bar_chart(df.set_index("Hour")[key].abs() if key == "discount" else df.set_index("Hour")[key], color=color, height=240)
    st.markdown("#### What this report says")
    for line in bullets.pos_bullets(s):
        st.markdown(line)
    st.markdown("#### Hours worth a look")
    pointers = list(posmod.flags(rep, 0.15)) + posmod.unusual_hours(rep)
    if pointers:
        for x in pointers:
            st.markdown("- " + x.text)
    else:
        st.write("No hour crossed the review pointers.")
    st.caption("These are pointers, not findings: a promotion, a quiet hour or a reporting gap can explain them. FINCH never links a sale to a person.")
    st.markdown("#### File checks")
    for c in posmod.validate(rep):
        icon = {True: "✅", False: "⚠️", None: "➖"}[c.ok]
        st.markdown(f"{icon} **{c.name}**: {c.detail}")
    for n in rep.notes:
        st.markdown(f"ℹ️ {n}")


def render():
    st.title("Upload & Analyze")
    st.markdown('<span style="background:#1F6F4A;color:#fff;padding:2px 10px;border-radius:12px;font-size:0.8rem;font-weight:600">'
                "GENUINE NEW ANALYSIS · calculated from the file you upload</span>", unsafe_allow_html=True)
    st.markdown("Upload a restaurant sales report (**.xlsx or .csv**, hourly totals, any column names) and FINCH calculates sales, customers, discounts, "
                "the busiest hours and review pointers **from your file**, using the same code as the local Windows version. Nothing on this page is simulated "
                "or precomputed. The Soba House pilot is a separate page.")
    with st.expander("What happens to your file (read before uploading)", expanded=True):
        st.markdown(f"- Access needs a code from the FINCH team. Files up to {MAX_MB} MB.\n"
                    "- The file is read in memory/a temporary folder and deleted immediately. FINCH does not save, log, publish or commit it.\n"
                    "- Your table stays in this browser session's memory on the hosting server until you press **Clear my data**, refresh, or close the tab.\n"
                    "- **This site runs on Streamlit Community Cloud, a free third-party host. Your file passes through its servers.** Do not upload anything "
                    "you are not allowed to share with a third-party host. Bill-level or customer-identifying data should not be uploaded; hourly totals are enough.\n"
                    "- For fully private analysis, use the local Windows version, where nothing leaves the computer.")
    if not _gate():
        _cctv_note()
        return
    up = st.file_uploader("Sales report (.xlsx or .csv)", type=["xlsx", "csv"], key="up_file")
    if up is not None and st.session_state.get("up_name") != (up.name, up.size):
        _clear()
        st.session_state["up_authed"] = True
        try:
            st.session_state["up_rows"] = _read(up)
            st.session_state["up_name"] = (up.name, up.size)
        except posmap.PosMapError as ex:
            st.error(str(ex))
    if st.session_state.get("up_rows"):
        _mapping_ui(st.session_state["up_rows"])
        if st.session_state.get("up_report") is not None:
            _insights(st.session_state["up_report"])
        if st.button("Clear my data", key="up_clear"):
            _clear()
            st.session_state["up_authed"] = True
            st.rerun()
    _cctv_note()


def _cctv_note():
    st.markdown("### CCTV recordings")
    st.info("**CCTV analysis is not available on this website, and there is no upload button for it.** Detecting people with YOLO needs a GPU or "
            "a much larger server than this free hosting provides: on our own PC a 20-second clip took about 50 seconds and about 2 GB of memory, and the "
            "required software is several GB. The real CCTV pipeline (restaurant and camera setup, table zones, YOLO occupancy, evidence clips, "
            "management summary) runs in the local Windows version of FINCH. A hosted version would need a separate backend (see the project notes).")

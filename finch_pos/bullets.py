"Plain sentences about a POS summary (copied from the local FINCH product; only mentions figures the report really contains)."


def _fmt_money(x):
    return f"{x:,.0f}" if x is not None else "n/a"


def pos_bullets(s: dict) -> list:
    """Plain sentences about a POS summary that only mention figures the report really contains."""
    basis = s.get("sales_basis", "net")
    total = s.get("sales_total", s.get("net_total"))
    label = "Net sales" if basis == "net" else "Gross sales (no net column was mapped)"
    line = f"- {label} for {s['date']}: **{_fmt_money(total)}**"
    if s.get("customers_total") is not None:
        line += f" from {s['customers_total']:.0f} customers"
    if s.get("bills_total") is not None:
        line += f"{' and' if s.get('customers_total') is not None else ' from'} {s['bills_total']:.0f} bills (column meaning to be confirmed with the POS provider)"
    out = [line + ".", f"- Busiest hour by sales: **{s['peak_sales_hour']}**."
           + (f" Most customers: **{s['peak_customers_hour']}** ({s['peak_customers']:.0f})." if s.get("peak_customers_hour") else "")]
    if s.get("discount_share") is not None:
        out.append(f"- Discounts were {100 * abs(s['discount_share']):.1f}% of gross sales.")
    names = {"net": "net sales", "gross": "gross sales", "discount": "discounts", "customers": "customer counts", "bills": "bill counts"}
    if s.get("missing"):
        out.append("- Not in this report (so not analysed): " + ", ".join(names[k] for k in s["missing"]) + ".")
    return out

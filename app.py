"""FINCH Prototype 2 - public showcase. ASCII-only source (symbols as \\u escapes).

This site shows PRECOMPUTED results. It does not run YOLO, does not accept recordings or sales reports, and has no live camera.
The real, reusable analysis product is the local Windows version of FINCH.
"""
import json
import random
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

import upload_page

HERE = Path(__file__).resolve().parent
DATA = json.loads((HERE / "assets" / "pilot_data.json").read_text(encoding="utf-8"))
CLIP = HERE / "assets" / "pilot_clip.mp4"
ORDER = ["Occupied", "Empty", "Needs Review", "Cannot Determine"]
COLORS = ["#4682B4", "#C8C8BE", "#F0A202", "#7B4FA3"]
DASH = "—"

st.set_page_config(page_title="FINCH Prototype 2", page_icon="\U0001F426", layout="wide")

LABELS = {
    "real": ("REAL · Soba House pilot, precomputed from actual recordings", "#1F6F4A"),
    "pos": ("REAL · Soba House sales report, aggregated hourly totals", "#1F6F4A"),
    "sim": ("SIMULATED · fictional example, not a real restaurant", "#8A5A00"),
    "local": ("LOCAL WINDOWS VERSION ONLY · not available on this website", "#8A2D2D"),
    "future": ("FUTURE · not built yet", "#555555"),
}


def badge(*keys):
    st.markdown(" ".join(f'<span style="background:{LABELS[k][1]};color:#fff;padding:2px 10px;border-radius:12px;font-size:0.8rem;font-weight:600">'
                         f"{LABELS[k][0]}</span>" for k in keys), unsafe_allow_html=True)


def minutes_chart(tm):
    rows = [{"Table": f"Table {k}", "Status": s, "Minutes": round(v.get(s, 0.0), 2)} for k, v in tm.items() for s in ORDER]
    return alt.Chart(pd.DataFrame(rows)).mark_bar().encode(
        x=alt.X("Table:N", sort=[f"Table {k}" for k in tm], title=None, axis=alt.Axis(labelAngle=0)), y=alt.Y("Minutes:Q", stack="zero"),
        color=alt.Color("Status:N", sort=ORDER, scale=alt.Scale(domain=ORDER, range=COLORS)), tooltip=["Table", "Status", "Minutes"]).properties(height=300)


def timeline_chart(segs):
    df = pd.DataFrame(segs)
    tabs = sorted(df["table"].unique(), key=lambda k: int(k) if str(k).isdigit() else 999)
    df["Table"] = "Table " + df["table"].astype(str)
    return alt.Chart(df).mark_bar(height=14).encode(
        x=alt.X("start_min:Q", title="Minutes from the start of the analysed period"), x2="end_min:Q",
        y=alt.Y("Table:N", sort=["Table " + str(t) for t in tabs], title=None),
        color=alt.Color("state:N", title="Status", sort=ORDER, scale=alt.Scale(domain=ORDER, range=COLORS)),
        tooltip=["Table", "state", alt.Tooltip("start_min:Q", format=".1f"), alt.Tooltip("end_min:Q", format=".1f")]).properties(height=300)


# ------------------------------------------------------------------ pages
def _secs(hms):
    h, m, s = (int(x) for x in str(hms).split(":"))
    return h * 3600 + m * 60 + s


def overlaps(periods):
    """[(label_a, label_b, shared_minutes)] for analysed periods of the same date that share footage."""
    out = []
    for i, a in enumerate(periods):
        for b in periods[i + 1:]:
            if a["recording_date"] != b["recording_date"]:
                continue
            lo, hi = max(_secs(a["video_start"]), _secs(b["video_start"])), min(_secs(a["video_end"]), _secs(b["video_end"]))
            if hi > lo:
                out.append((f"{a['video_start']}–{a['video_end']}", f"{b['video_start']}–{b['video_end']}", (hi - lo) / 60))
    return out


def page_home():
    st.title("FINCH — Prototype 2")
    st.markdown("**AI-assisted review of restaurant CCTV and hourly sales.** FINCH points a person to moments worth looking at. "
                "It does not judge staff or customers and does not identify anyone.")
    st.info("**This website shows precomputed Soba House results and a fictional example, and it can analyse a sales report (POS) that you upload "
            "(access code required).** It cannot analyse CCTV recordings and has no live camera. "
            "CCTV analysis with the YOLO person detector runs in the local Windows version of FINCH.")
    st.markdown("### What each label on this site means")
    for k in ("real", "pos", "sim", "local", "future"):
        badge(k)
    st.markdown("### What works where")
    st.dataframe(pd.DataFrame([
        ["Browse the real Soba House pilot results", "Yes", "Yes"],
        ["Explore a fictional example restaurant", "Yes", "Yes"],
        ["Add a restaurant, cameras and table zones", "No", "Yes (local Windows version)"],
        ["Analyse a CCTV recording with YOLO (progress, cancel)", "No", "Yes (local Windows version)"],
        ["Import a POS report (xlsx/csv) with column mapping and get hourly insights", "Yes, genuine analysis (access code, session only)", "Yes"],
        ["Review unclear moments with evidence clips and record a decision", "Example only", "Yes (local Windows version)"],
        ["Live CCTV monitoring", "No", "Future, not built"]],
        columns=["Function", "This website", "FINCH on the restaurant's computer"]), hide_index=True, width="stretch")
    st.caption("FINCH is a student prototype tested only at one restaurant (Soba House). "
               "Data handling: in the local Windows version, recordings and sales files stay on the restaurant's own computer. "
               "On this website nothing is stored by FINCH, but a sales report you upload is processed in memory on the free hosting provider's servers (see Upload & Analyze), "
               "so upload only what you are allowed to share. CCTV recordings cannot be uploaded here.")


def page_pilot():
    d = DATA
    st.title(f"Soba House {DASH} Real Pilot")
    badge("real", "pos")
    st.info("**Genuine, previously computed results** from Soba House recordings (1 Nov 2026) and the restaurant's own hourly sales report, "
            "shared with the owner's permission. **This is not a live feed and nothing here is analysed live.**")
    st.markdown(f"**Camera:** {d['camera']}. FINCH's purpose: show a manager where a table's status was unclear or changed, from the restaurant's own data.")

    st.header("1. Annotated CCTV excerpt")
    if CLIP.is_file():
        st.video(str(CLIP))
        st.markdown("A 40-second excerpt from a saved analysis. Tables are outlined and named T1–T10; blue-grey = occupied, pale = empty, amber = unsure. "
                    "Boxes are people found by the YOLO detector (no identity). The clip is rendered from saved detections; nothing is re-detected.")
    else:
        st.warning("The annotated clip is not published yet. It is added only after the restaurant-side approval of the exact file.")

    st.header("2. Real occupancy analysis")
    c = st.columns(3)
    c[0].metric("Analysed periods", len(d["periods"]))
    c[1].metric("Minutes of footage analysed", f"{d['analysed_minutes']:.0f}")
    if d.get("recording_hours"):
        c[2].metric("Share of the recording", f"{100 * d['analysed_minutes'] / (d['recording_hours'] * 60):.1f}%")
    listed = sum(p["minutes"] for p in d["periods"])
    ov = overlaps(d["periods"])
    st.caption(f"Selected periods only, not the whole day. The {len(d['periods'])} periods below add up to {listed:.0f} minutes, but "
               + (f"{len(ov)} pair(s) of them cover some of the same footage, so the distinct footage analysed is {d['analysed_minutes']:.0f} minutes. "
                  "The headline figure and the share use the distinct footage."
                  if ov else f"none overlap, so the distinct footage analysed is also {d['analysed_minutes']:.0f} minutes."))
    if ov:
        st.markdown("**Overlapping periods:** " + "; ".join(f"{a} and {b} share about {m:.1f} min" for a, b, m in ov) + ".")
    if ov:
        st.caption("The per-table minutes in the chart below add up all listed periods, so overlapping footage is counted in them more than once "
                   f"(they total {sum(sum(v.values()) for v in d['table_minutes'].values()) / max(len(d['table_minutes']), 1):.0f} minutes per table versus "
                   f"{d['analysed_minutes']:.0f} distinct minutes). Review items that fall on the same moment in overlapping periods are listed once.")
    st.markdown("**Minutes each table spent in each status, over all analysed periods**")
    st.altair_chart(minutes_chart(d["table_minutes"]), width="stretch")
    pid = st.selectbox("Timeline of one analysed period", [p["id"] for p in sorted(d["periods"], key=lambda p: -p["minutes"])],
                       format_func=lambda i: next(f"{p['recording_date']} · video {p['video_start']}–{p['video_end']} · camera clock about {p['clock_start']}–{p['clock_end']}"
                                                  for p in d["periods"] if p["id"] == i))
    if d["segments"].get(pid):
        st.altair_chart(timeline_chart(d["segments"][pid]), width="stretch")
    st.dataframe(pd.DataFrame(d["periods"]).rename(columns={"id": "Period", "recording_date": "Date", "video_start": "Video start", "video_end": "Video end",
                                                            "clock_start": "Camera clock start", "clock_end": "Camera clock end", "minutes": "Minutes"}),
                 hide_index=True, width="stretch")

    st.header("3. Real Needs Review examples")
    std = [r for r in d["review_items"] if r["category"] == "needs_review"]
    exp = [r for r in d["review_items"] if r["category"] == "experimental"]
    st.markdown(f"In these periods FINCH raised **{len(std)}** standard review items (it could not tell whether a table was occupied) and "
                f"**{len(exp)}** experimental lead(s). A review item is uncertainty, not a report of a problem.")
    for r in sorted(std, key=lambda r: -r["duration_s"])[:5]:
        with st.expander(f"Table {r['table']} · {r['recording_date']} · camera clock about {r['camera_clock'] or '?'} · about {r['duration_s']} s"):
            st.markdown(f"- **What FINCH saw:** {r['observation']}\n- **Why flagged:** {r['reason']}\n- **What remains uncertain:** {r['inference']}\n"
                        "- **What a manager would do:** watch the evidence clip in the local version and record whether FINCH was right, wrong, or cannot be told.")
    if exp:
        st.warning("Experimental, not validated: possible delayed table clearing. In our manual review, 4 of 4 estimated customer departures were staff or manager movements.")

    st.header("4. Real Soba House sales insights (hourly totals)")
    p = d["pos"]
    k = st.columns(5)
    k[0].metric("Net sales", f"{p['net_total']:,.0f}")
    k[1].metric("Customers", f"{p['customers_total']:,.0f}")
    k[2].metric("Bills*", f"{p['bills_total']:,.0f}")
    k[3].metric("Discounts", f"{abs(p['discount_total']):,.0f}")
    k[4].metric("Busiest hour (sales)", p["peak_sales_hour"])
    df = pd.DataFrame(p["hours"]).set_index("hour")
    g = st.columns(2)
    g[0].markdown("**Net sales by hour**")
    g[0].bar_chart(df["net"], color="#7B8FA3", height=240)
    g[1].markdown("**Customers by hour**")
    g[1].bar_chart(df["customers"], color="#9AA5B1", height=240)
    st.caption(f"Date {p['date']}. Hourly aggregates only: the public site contains no bill-level data and no transaction identifiers. "
               "*The original report calls this column จำนวน; we assume it counts bills but have not confirmed this with the POS provider. "
               "Amounts are as shown in the report.")

    st.header("5. What we checked and what we found")
    st.markdown("A person's own observations were used to **evaluate** FINCH. **The labels were not used to retrain the YOLO detector.**")
    ev = d["evaluation"]
    if ev["samples"]:
        st.dataframe(pd.DataFrame([{"Sample": x["label"], "Labelled frames": x["labelled_frames"], "Table-checks": x["table_checks"],
                                    "Firm answers": x["firm_answers"], "Firm answers matching the person": x["correct_firm"],
                                    "Said Occupied, person said empty": x["false_occupied"], "Said Empty, person said occupied": x["missed_occupied"],
                                    "Flagged for review": x["flagged"]} for x in ev["samples"]]), hide_index=True, width="stretch")
    st.warning("**Limits:** these are two 10-minute development windows used while building and fixing the logic. They are not an independent test, "
               "so no overall accuracy figure is given. Separate untouched test windows have not been analysed yet.")
    cr = ev.get("clip_review")
    if cr:
        st.markdown(f"**A person reviewed {cr['clips']} short clips** and marked {cr['events']} events in {cr['clips_with_events']} of them. "
                    + (f"FINCH suggested {cr['finch_departures']} customer departures in these clips; the person confirmed {cr['departures_confirmed']}. "
                       if "finch_departures" in cr else "")
                    + (f"The person marked {cr['human_events_not_suggested']} events FINCH did not suggest at that table and time. " if "human_events_not_suggested" in cr else "")
                    + "No role was decided from clothing and nobody is identified.")

    st.header("6. Pilot summary")
    a, b = st.columns(2)
    a.markdown("**What FINCH does today (local Windows version)**\n\n- Finds people in recorded footage with YOLO and reports Occupied / Empty / Needs Review / Cannot Determine per table.\n"
               "- Shows evidence clips and records a person's review decision.\n- Reads an hourly sales report and lists review pointers.")
    b.markdown("**Still needs validation**\n\n- Accuracy on untouched windows, other days, cameras and restaurants.\n- The delayed-clearing idea (experimental).\n"
               "- The meaning of the POS bills column.\n\n**Future, not built**\n\n- Live CCTV monitoring and automatic CCTV/POS import.")


def fictional():
    rnd = random.Random(7)
    tables = [str(i) for i in range(1, 7)]
    segs, mins = [], {}
    for t in tables:
        x, state = 0.0, rnd.choice(["Empty", "Occupied"])
        while x < 30:
            d = min(30 - x, rnd.uniform(3, 9))
            if rnd.random() < 0.08:
                state = "Needs Review"
            segs.append({"table": t, "state": state, "start_min": x, "end_min": x + d})
            mins.setdefault(t, {})
            mins[t][state] = mins[t].get(state, 0) + d
            state = "Empty" if state == "Occupied" else "Occupied"
            x += d
    hours = pd.DataFrame({"hour": [f"{h}:00" for h in range(10, 20)], "net": [rnd.randint(600, 4200) for _ in range(10)],
                          "customers": [rnd.randint(5, 40) for _ in range(10)]}).set_index("hour")
    return segs, mins, hours


def page_sample():
    st.title("Try a fictional example")
    badge("sim")
    st.warning("**Everything on this page is invented** by a random generator to show how FINCH's screens work. It is not a real restaurant, "
               "not real footage, and not a result of any analysis. Use it only to explore the layout.")
    segs, mins, hours = fictional()
    st.markdown("### Sample Bistro — 6 tables, 30 minutes (fictional)")
    st.altair_chart(timeline_chart(segs), width="stretch")
    st.altair_chart(minutes_chart(dict(sorted(mins.items()))), width="stretch")
    st.markdown("### Fictional hourly sales")
    g = st.columns(2)
    g[0].bar_chart(hours["net"], color="#7B8FA3", height=220)
    g[1].bar_chart(hours["customers"], color="#9AA5B1", height=220)
    st.markdown("### Fictional review items (taken from the invented timeline above)")
    nr = sorted((s for s in segs if s["state"] == "Needs Review"), key=lambda s: s["start_min"])
    st.markdown(f"The invented timeline above contains **{len(nr)}** Needs Review stretch(es). Each is listed here with the same table and time.")
    for s in nr:
        secs = round((s["end_min"] - s["start_min"]) * 60)
        clock = f"12:{int(s['start_min']):02d}:{int((s['start_min'] % 1) * 60):02d}"
        with st.expander(f"Table {s['table']} · {s['start_min']:.1f} min into the period · camera clock about {clock} · about {secs} s"):
            st.markdown("- **What FINCH saw (invented):** the table's status could not be decided for this stretch.\n"
                        "- **What a manager would do:** watch the evidence clip and record whether FINCH's status was right, wrong, or cannot be told.")
    if not nr:
        st.caption("This invented example happens to contain no Needs Review stretch.")
    st.info("To use FINCH with your own restaurant's recordings and sales report, you need the local Windows version.")


def page_local():
    st.title("The local Windows version")
    badge("local", "future")
    st.markdown("This website only shows results. The product itself runs on the restaurant's own computer and does the following.")
    st.markdown("**Works today (local Windows version only)**\n\n- Create a restaurant and add cameras; define each camera's table zones once.\n"
                "- Choose a CCTV recording where it is stored (large files are never copied) and a time to analyse; run the YOLO person detector with progress and a safe cancel.\n"
                "- See Occupied / Empty / Needs Review / Cannot Determine per table, timelines and evidence clips.\n"
                "- Import a POS report in .xlsx or .csv with any column names, match the columns once, and read hourly insights.\n"
                "- Combine both in a Management Summary that compares the periods each one covers (it never links one sale to one event).\n\n"
                "**Future, not built:** live CCTV monitoring, automatic import from the camera system and the POS, and detection trained on the restaurant's own labelled footage.")
    st.caption("A browser website cannot take multi-gigabyte recordings or run the detector on this free hosting, so those functions are deliberately not offered here.")


PAGES = {"Start Here": page_home, "Upload & Analyze": upload_page.render, f"Soba House {DASH} Real Pilot": page_pilot,
         "Try a fictional example": page_sample, "Local Windows version": page_local}
with st.sidebar:
    st.markdown("## FINCH")
    st.caption("Restaurant operations monitor · Prototype 2 · public showcase")
    choice = st.radio("Go to", list(PAGES), label_visibility="collapsed")
    st.divider()
    st.caption("Precomputed pilot results, a fictional sample, and POS-report analysis (access code). No CCTV upload, no live analysis, no cameras.")
PAGES[choice]()

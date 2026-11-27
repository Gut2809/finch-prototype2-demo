# FINCH Prototype 2 - public showcase

A read-only website that shows **precomputed** results of the FINCH restaurant-monitoring prototype:
the real Soba House pilot (Camera 8 occupancy, review examples, hourly sales totals, evaluation counts),
a clearly labelled **fictional** sample restaurant, and an explanation of what only works in the local Windows version.

It does **not** run YOLO, accept recordings or sales reports, or connect to cameras.
The reusable analysis product (CCTV + POS import, YOLO occupancy, evidence clips, management summary) runs locally on the restaurant's computer
and is not part of this repository.

Run locally: `pip install -r requirements.txt` then `streamlit run app.py`.
Data: `assets/pilot_data.json` (aggregates only, generated from saved analysis results). No recordings, no bill-level sales data.

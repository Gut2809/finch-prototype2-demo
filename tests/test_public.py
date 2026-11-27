"""Public-site tests: every page renders, labels exist, and no private data can be in the shipped assets."""
import json
from pathlib import Path

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
APP = str(ROOT / "app.py")


def test_every_page_renders_with_labels():
    at = AppTest.from_file(APP, default_timeout=60).run()
    for p in at.sidebar.radio[0].options:
        at.sidebar.radio[0].set_value(p).run()
        assert not at.exception, (p, [e.value for e in at.exception])
    at.sidebar.radio[0].set_value("Try a fictional example").run()
    assert "invented" in " ".join(w.value for w in at.warning)
    at.sidebar.radio[0].set_value("Start Here").run()
    assert "cannot analyse CCTV recordings" in " ".join(i.value for i in at.info)


def test_pilot_page_states_limits_and_not_live():
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.sidebar.radio[0].set_value([o for o in at.sidebar.radio[0].options if "Real Pilot" in o][0]).run()
    blob = " ".join([i.value for i in at.info] + [w.value for w in at.warning])
    assert "not a live feed" in blob and "not an independent test" in blob and "no overall accuracy figure" in blob
    assert "were not used to retrain" in "\n".join(m.value for m in at.markdown)


def test_shipped_data_has_no_paths_videos_or_identifiers():
    raw = (ROOT / "assets" / "pilot_data.json").read_text(encoding="utf-8")
    low = raw.lower()
    for bad in ("c:\\\\", "c:/", "users", ".avi", ".mp4", ".xlsx", "downloads", "@gmail", "video_path", "bill_no", "receipt"):
        assert bad not in low, bad
    d = json.loads(raw)
    assert set(d["pos"]["hours"][0]) == {"hour", "net", "gross", "discount", "bills", "customers"}
    assert all("video" not in r for r in d["review_items"])


def test_no_forbidden_file_types_in_repo():
    bad = [p.name for p in ROOT.rglob("*") if p.is_file() and ".git" not in p.parts and p.suffix.lower() in {".avi", ".mkv", ".mov", ".xlsx", ".csv", ".npz", ".pt", ".png", ".jpg"}]
    assert bad == []




class FakeUpload:
    def __init__(self, name, data):
        self.name, self._d, self.size = name, data, len(data)

    def getbuffer(self):
        return memoryview(self._d)


CSV = (b"Time,Total Sales,Disc,Tickets,Pax\n2026-11-01 10:00,1000,100,5,12\n2026-11-01 11:00,2000,400,9,20\n"
       b"2026-11-01 12:00,3500,0,14,31\n2026-11-01 13:00,1800,50,8,16\n2026-11-01 14:00,900,0,4,8\n2026-11-01 15:00,700,0,3,6\n")


def test_upload_is_closed_without_an_access_code(monkeypatch):
    monkeypatch.delenv("FINCH_UPLOAD_CODE", raising=False)
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.sidebar.radio[0].set_value("Upload & Analyze").run()
    assert not at.exception, [e.value for e in at.exception]
    assert "switched off" in " ".join(w.value for w in at.warning)
    assert not at.get("file_uploader")                                   # no upload widget can even be reached
    assert "not available on this website" in " ".join(i.value for i in at.info)


def test_wrong_code_is_refused_and_right_code_opens_it(monkeypatch):
    monkeypatch.setenv("FINCH_UPLOAD_CODE", "open-sesame-test")
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.sidebar.radio[0].set_value("Upload & Analyze").run()
    at.text_input(key="up_code_input").set_value("wrong").run()
    assert "not correct" in " ".join(e.value for e in at.error) and not at.get("file_uploader")
    at.text_input(key="up_code_input").set_value("open-sesame-test").run()
    assert at.get("file_uploader")


def test_real_analysis_matches_the_uploaded_numbers_and_leaves_no_file(tmp_path):
    import tempfile
    import upload_page
    from finch_pos import bullets, pos as posmod, posmap
    before = set(Path(tempfile.gettempdir()).glob("finch_up_*"))
    rows = upload_page._read(FakeUpload("cafe.csv", CSV))
    assert set(Path(tempfile.gettempdir()).glob("finch_up_*")) == before    # the temporary copy is gone
    h = posmap.guess_header_row(rows)
    rep = posmap.build_report(rows, {"header_row": h, **posmap.suggest_mapping(rows[h])}, "cafe.csv")
    s = posmod.summarize(rep)
    assert (s["net_total"], s["customers_total"], s["bills_total"], s["discount_total"]) == (9900.0, 93, 43, 550.0)
    assert s["peak_sales_hour"] == "12:00" and "nan" not in "\n".join(bullets.pos_bullets(s)).lower()


def test_bad_uploads_are_refused_with_a_reason():
    import pytest
    import upload_page
    from finch_pos import posmap
    with pytest.raises(posmap.PosMapError, match="Only .xlsx and .csv"):
        upload_page._read(FakeUpload("clip.mp4", b"x" * 10))
    with pytest.raises(posmap.PosMapError, match="up to 5 MB"):
        upload_page._read(FakeUpload("big.csv", b"a,b\n" + b"1,2\n" * (2_000_000)))


def test_overlapping_periods_are_disclosed_and_fictional_review_items_match_the_timeline():
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.sidebar.radio[0].set_value([o for o in at.sidebar.radio[0].options if "Real Pilot" in o][0]).run()
    cap = " ".join(c.value for c in at.caption)
    d = json.loads((ROOT / "assets" / "pilot_data.json").read_text(encoding="utf-8"))
    listed = sum(p["minutes"] for p in d["periods"])
    assert f"add up to {listed:.0f} minutes" in cap and f"{d['analysed_minutes']:.0f}" in cap
    at.sidebar.radio[0].set_value("Try a fictional example").run()
    md = " ".join(m.value for m in at.markdown)
    import re
    n = int(re.search(r"contains \*\*(\d+)\*\* Needs Review", md).group(1))
    assert len(at.expander) >= n                                           # one listed item per Needs Review stretch in the chart data
    assert "Table 4 \u00b7 camera clock about 12:14" not in " ".join(e.label for e in at.expander)
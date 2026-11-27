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
    assert "cannot analyse new recordings" in " ".join(i.value for i in at.info)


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



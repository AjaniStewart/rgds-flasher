from rgds_flasher.progress import Progress, fmt


def test_fmt_uses_decimal_units_like_finder():
    assert fmt(0) == "0 B"
    assert fmt(999) == "999 B"
    assert fmt(62_500_000_000) == "62.5 GB"
    assert fmt(4_000_000_000_000) == "4.0 TB"


def test_progress_reports_updates_and_keeps_the_log_short():
    seen = []
    p = Progress(seen.append)
    p.set(force=True, phase="write", fraction=0.5, message="halfway")
    assert seen[-1]["phase"] == "write" and seen[-1]["fraction"] == 0.5
    for i in range(450):
        p.log("line %d" % i)
    assert len(p.state["log"]) == 400 and p.state["log"][-1] == "line 449"

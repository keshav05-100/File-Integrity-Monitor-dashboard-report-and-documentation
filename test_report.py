import report


def test_parse_log(tmp_path):
    log = tmp_path / "w.log"
    log.write_text("2026-01-01 10:00:00,123 INFO Monitor started on /x\n"
                   "2026-01-01 10:00:05,001 INFO ADDED 'a b.txt'\n"
                   "2026-01-01 10:00:09,002 ERROR Scan failed: gone\n")
    assert report.parse_log(log) == [
        {"time": "2026-01-01 10:00:05", "type": "ADDED", "file": "a b.txt"},
        {"time": "2026-01-01 10:00:09", "type": "SCAN FAILED", "file": "gone"}]


def test_missing_log(tmp_path):
    assert report.parse_log(tmp_path / "none.log") == []


def test_report_escapes_names(tmp_path):
    events = [{"time": "t", "type": "ADDED", "file": "a|`<b>"}]
    text = report.build_report(events, ("OK", []), tmp_path / "none.json")
    assert "`a\\|'<b>`" in text

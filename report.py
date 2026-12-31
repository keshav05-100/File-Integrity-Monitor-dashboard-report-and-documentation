#!/usr/bin/env python3
"""Turn filewatch.log into change events and a Markdown integrity report."""
import ast
import re
from collections import Counter
from datetime import datetime

import hash_monitor as hm

REPORT = hm.HERE / "integrity_report.md"
CHANGE = re.compile(r"^(\S+ \S+?),\d+ \w+ (ADDED|MODIFIED|DELETED|UNREADABLE) (.+)$")
FAILED = re.compile(r"^(\S+ \S+?),\d+ ERROR Scan failed: (.+)$")


def parse_log(path):
    """Return a list of {time, type, file}, oldest first."""
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except FileNotFoundError:
        return []
    events = []
    for line in lines:
        if m := CHANGE.match(line):
            when, kind, raw = m.groups()
            try:
                name = ast.literal_eval(raw)   # the log stores names with %r
            except (ValueError, SyntaxError):
                name = raw
        elif m := FAILED.match(line):
            (when, name), kind = m.groups(), "SCAN FAILED"
        else:
            continue
        events.append({"time": when, "type": kind, "file": str(name)})
    return events


def status(folder=hm.TEST_FOLDER, baseline=hm.BASELINE, config=hm.CONFIG):
    """Compare the folder with the baseline now. Return (headline, details)."""
    try:
        ignore = hm.load_config(config)["ignore"]
        old = hm.load_baseline(baseline, ignore)
        changes = hm.compare(old, hm.snapshot(folder, ignore))
    except FileNotFoundError:
        return "NOT CHECKED: no baseline or folder", []
    except (OSError, ValueError) as error:
        return f"NOT CHECKED: {error}", []
    details = [(kind.upper(), p) for kind, paths in changes.items() for p in paths]
    if any(kind != "UNREADABLE" for kind, _ in details):
        return "CHANGED since baseline", details
    if details:
        return "INCOMPLETE: unreadable files", details
    return "OK: matches baseline", details


def cell(text):
    """Show a file name as plain code, so it can't inject Markdown or HTML."""
    clean = "".join(c if c.isprintable() else "?" for c in text)
    return "`" + clean.replace("`", "'").replace("|", "\\|") + "`"


def build_report(events, current, baseline=hm.BASELINE):
    headline, details = current
    lines = ["# Integrity report", "",
             f"Generated: {datetime.now():%Y-%m-%d %H:%M:%S}", "",
             f"**Status: {headline}**", ""]
    if baseline.exists():
        lines += [f"Baseline SHA-256: `{hm.hash_file(baseline)}`", ""]
    lines += [f"- {kind}: {cell(path)}" for kind, path in details]
    lines += ["", "## Logged events by type", ""]
    counts = Counter(e["type"] for e in events)
    lines += [f"- {kind}: {n}" for kind, n in sorted(counts.items())] or ["None."]
    lines += ["", "## History", "", "| Time | Type | File |", "|---|---|---|"]
    lines += [f"| {e['time']} | {e['type']} | {cell(e['file'])} |" for e in events]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    REPORT.write_text(build_report(parse_log(hm.LOG_FILE), status()), encoding="utf-8")
    print(f"Report written: {REPORT.name}")

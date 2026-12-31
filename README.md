# File Integrity Monitor

A small Python tool that records SHA-256 hashes of files and alerts you when
they are added, modified or deleted.

**Ethical note:** Scanning or attacking systems you do not own or have written
permission to test is illegal. This tool only monitors your own `test_folder`.

![Dashboard](screenshots/dashboard.png)

## Features

- Saved baseline and one-time check, including subfolders
- Live monitor with colour alerts, desktop notification and timestamped log
- Ignore list, and handling of locked or vanishing files
- Dashboard: status, counts by type, timeline, latest changes
- Markdown integrity report

## Setup (Kali / Linux, Python 3.10+)

    python3 -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt
    sudo apt install libnotify-bin   # optional desktop popups

## Usage

    python3 hash_monitor.py baseline     # save the trusted state
    python3 hash_monitor.py check        # compare once (exit 0 ok, 1 changed, 2 error)
    python3 hash_monitor.py watch 2      # monitor every 2 s, Ctrl+C to stop
    streamlit run dashboard.py           # run from this folder (localhost only)
    python3 report.py                    # write integrity_report.md
    python3 -m pytest                    # tests

Ignore patterns and interval are in `monitor_config.json`.

## Where this fits in real defence

File integrity monitoring (FIM) is a **detective** control: it tells defenders
that something changed, so they can investigate. It is used to spot web page
defacement, unexpected edits to system configuration, new SSH keys or cron jobs
left for persistence, and replaced programs. NIST SP 800-53 (SI-7) covers
integrity checking, and PCI DSS v4 (11.5.2) requires change detection on
critical files. Real tools include AIDE, Tripwire and Wazuh.

In a SOC, an analyst would check each alert: was the change expected, who made
it, and what else happened around that time?

## Limitations

- **Baseline tampering:** an attacker who edits a file and also rewrites
  `baseline.json` (or runs `baseline` again) makes `check` report OK. Keep a copy
  or its hash on another machine or read-only media, or sign it with a key the
  monitored machine does not hold. The report prints the baseline's SHA-256.
- **The tool itself:** an attacker with enough access can stop the monitor,
  change the script or config, or delete the log. Send logs to another machine.
- **Gaps:** a change made and undone between two scans is missed.
- **Ignore list:** ignored files are not monitored at all.
- **Scope:** only file contents and names are checked, not permissions or owner.
  Links to folders are not followed.
- **No attribution or prevention:** it cannot say who made a change or stop it.
  Linux `auditd` can record who did.
- A rename appears as one deleted and one added.

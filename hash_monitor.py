import hashlib
import json
import logging
import os
import shutil
import subprocess
import sys
import time
from fnmatch import fnmatch
from pathlib import Path

HERE = Path(__file__).resolve().parent
TEST_FOLDER = HERE / "test_folder"
BASELINE = HERE / "baseline.json"   # kept outside the monitored folder
CONFIG = HERE / "monitor_config.json"
LOG_FILE = HERE / "filewatch.log"
DEFAULTS = {"ignore": ["*.tmp", ".git"], "interval": 5}
RED, YELLOW, GREEN = "31", "33", "32"

log = logging.getLogger("filewatch")


def load_config(path):
    """Read the ignore list and interval. Raise ValueError if they are wrong."""
    try:
        data = json.loads(path.read_text())
        if not isinstance(data, dict):
            raise ValueError("the config file must be a JSON object")
        config = {**DEFAULTS, **data}
    except FileNotFoundError:
        return dict(DEFAULTS)
    ignore, interval = config["ignore"], config["interval"]
    if not isinstance(ignore, list) or not all(isinstance(p, str) for p in ignore):
        raise ValueError('"ignore" must be a list of patterns')
    if not isinstance(interval, (int, float)) or not interval > 0:
        raise ValueError('"interval" must be a number above 0')
    return config


def is_ignored(path, patterns):
    """True if the whole relative path, or any part of it, matches a pattern."""
    names = [path, *path.rstrip("/").split("/")]
    return any(fnmatch(n, p.rstrip("/")) for n in names for p in patterns)


def hash_file(path):
    """Return the SHA-256 hash, or None if the file is locked or unreadable.

    FileNotFoundError is passed on, so the caller knows the file is gone.
    """
    sha = hashlib.sha256()
    try:
        with open(path, "rb") as f:
            while chunk := f.read(4096):   # read 4 KB at a time
                sha.update(chunk)
    except FileNotFoundError:
        raise
    except OSError:
        return None
    return sha.hexdigest()


def snapshot(folder, ignore=()):
    """Return {relative path: hash}. A None hash means unreadable.

    An unreadable subfolder is stored as "name/": None.
    """
    folder = Path(folder)
    result = {}

    def relative(path):
        return Path(path).relative_to(folder).as_posix()

    def on_error(error):
        if Path(error.filename) == folder:
            raise error                    # nothing can be scanned
        if not isinstance(error, FileNotFoundError):
            result[relative(error.filename) + "/"] = None

    for root, dirs, files in os.walk(folder, onerror=on_error):
        dirs[:] = [d for d in dirs
                   if not is_ignored(relative(Path(root) / d), ignore)]
        for name in files:
            path = Path(root) / name
            rel = relative(path)
            if is_ignored(rel, ignore):
                continue
            try:
                result[rel] = hash_file(path)
            except FileNotFoundError:
                pass                       # disappeared during the scan
    return result


def compare(old, new):
    """Return the differences between two snapshots."""
    blocked = tuple(p for p in new if p.endswith("/"))   # unreadable folders
    return {
        "added": sorted(p for p in new.keys() - old.keys() if not p.endswith("/")),
        "modified": sorted(p for p in old.keys() & new.keys()
                           if old[p] and new[p] and old[p] != new[p]),
        "deleted": sorted(p for p in old.keys() - new.keys()
                          if not p.endswith("/") and not p.startswith(blocked)),
        "unreadable": sorted(p for p in new if new[p] is None),
    }


def remember(old, new):
    """Next state: keep the last known hash of anything we could not read."""
    blocked = tuple(p for p in new if p.endswith("/"))
    state = {p: h for p, h in old.items() if p.startswith(blocked)}
    for path, digest in new.items():
        state[path] = digest or old.get(path)
    return state


def load_baseline(baseline, ignore=()):
    """Return the saved snapshot without ignored paths."""
    data = json.loads(baseline.read_text())
    if not isinstance(data, dict):
        raise ValueError("not a baseline")
    return {p: h for p, h in data.items() if not is_ignored(p, ignore)}


def save_baseline(folder, baseline, ignore=()):
    """Save a snapshot. Return the exit code."""
    hashes = snapshot(folder, ignore)
    if None in hashes.values():
        print("Baseline NOT saved: fix the unreadable files first.")
        return 2
    baseline.write_text(json.dumps(hashes, indent=2, sort_keys=True))
    print(f"Baseline saved: {len(hashes)} files.")
    return 0


def check(folder, baseline, ignore=()):
    """Compare folder with the baseline. Return the exit code."""
    try:
        old = load_baseline(baseline, ignore)
    except FileNotFoundError:
        print("No baseline yet. Run: python3 hash_monitor.py baseline")
        return 2
    except ValueError:
        print("Baseline is damaged.")
        return 2

    changes = compare(old, snapshot(folder, ignore))
    for section in ("added", "modified", "deleted"):
        print(f"\n{section.upper()} ({len(changes[section])})")
        for path in changes[section]:
            print(f"  {path}")

    if changes["unreadable"]:
        print(f"\nUNREADABLE ({len(changes['unreadable'])})")
        for path in changes["unreadable"]:
            print(f"  {path}")

    if changes["added"] or changes["modified"] or changes["deleted"]:
        return 1
    if changes["unreadable"]:
        print("\nCheck incomplete: some files could not be read.")
        return 2
    print("\nOK: no changes.")
    return 0


def alert(colour, message):
    """Print a timestamped line, in colour when the output is a terminal."""
    line = f"{time.strftime('%H:%M:%S')}  {message}"
    if sys.stdout.isatty():
        line = f"\033[1;{colour}m{line}\033[0m\a"   # \a is the terminal bell
    print(line, flush=True)


def notify(message):
    """Desktop notification, if notify-send is installed."""
    if shutil.which("notify-send"):
        try:
            subprocess.run(["notify-send", "File monitor", message],
                           timeout=3, capture_output=True)
        except (OSError, subprocess.TimeoutExpired):
            pass                       # the terminal alert is enough


def watch_once(folder, ignore, state, warned):
    """Scan once and report. Return (new state, unreadable paths)."""
    new = snapshot(folder, ignore)
    changes = compare(state, new)
    total = 0
    for kind, colour in (("added", GREEN), ("modified", YELLOW), ("deleted", RED)):
        for path in changes[kind]:
            # !r stops odd file names from faking extra log lines
            log.info("%s %r", kind.upper(), path)
            alert(colour, f"{kind.upper():<8} {path!r}")
            total += 1
    unreadable = set(changes["unreadable"])
    for path in sorted(unreadable - warned):       # warn once, not every scan
        log.warning("UNREADABLE %r", path)
        alert(YELLOW, f"UNREADABLE {path!r}")
    if total:
        notify(f"{total} change(s) detected")
    return remember(state, new), unreadable


def watch(folder, baseline, ignore, interval):
    """Check every few seconds until Ctrl+C. Return the exit code."""
    try:
        state = load_baseline(baseline, ignore)
        print("Comparing with the saved baseline.")
    except FileNotFoundError:
        state = None
        print("No baseline: watching for changes from now.")
    except ValueError:
        print("Baseline is damaged.")
        return 2

    log.info("Monitor started on %s", folder)
    print(f"Watching every {interval}s. Press Ctrl+C to stop.")
    warned, failed = set(), False
    try:
        while True:
            try:
                if state is None:
                    state = snapshot(folder, ignore)
                state, warned = watch_once(folder, ignore, state, warned)
                failed = False
            except OSError as error:       # e.g. the whole folder is gone
                if not failed:
                    log.error("Scan failed: %s", error)
                    alert(RED, f"SCAN FAILED: {error}")
                    notify("Scan failed")
                failed = True
            time.sleep(interval)
    except KeyboardInterrupt:
        print("\nMonitor stopped.")
        log.info("Monitor stopped")
        return 0


def main(argv):
    command = argv[0] if argv else "show"
    if command not in ("show", "baseline", "check", "watch"):
        print("Usage: python3 hash_monitor.py [baseline|check|watch [SECS]]")
        return 2
    try:
        config = load_config(CONFIG)
        ignore = config["ignore"]
        if command == "baseline":
            return save_baseline(TEST_FOLDER, BASELINE, ignore)
        if command == "check":
            return check(TEST_FOLDER, BASELINE, ignore)
        if command == "watch":
            interval = float(argv[1]) if len(argv) > 1 else config["interval"]
            if not interval > 0:
                raise ValueError("seconds must be above 0")
            handler = logging.FileHandler(LOG_FILE, encoding="utf-8")
            handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
            log.addHandler(handler)
            log.setLevel(logging.INFO)
            return watch(TEST_FOLDER, BASELINE, ignore, interval)
        for path, digest in sorted(snapshot(TEST_FOLDER, ignore).items()):
            print(f"{digest}  {path}" if digest else f"ERROR  cannot read {path}")
        return 0
    except ValueError as error:
        print(f"ERROR  bad setting: {error}")
    except OSError as error:
        print(f"ERROR  {error.filename}: {error.strerror}")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

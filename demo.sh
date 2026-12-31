#!/usr/bin/env bash
# Demo edits. First start:  python3 hash_monitor.py watch 2
set -e
cd "$(dirname "$0")"
f=test_folder/demo_file.txt
[ -e "$f" ] && { echo "$f already exists, remove it first"; exit 1; }
sleep 10; echo "1) create a file";  echo "hello"    > "$f"
sleep 12; echo "2) edit the file";  echo "tampered" > "$f"
sleep 12; echo "3) delete the file"; rm "$f"
sleep 6;  echo "Done. Now show the dashboard and download the report."

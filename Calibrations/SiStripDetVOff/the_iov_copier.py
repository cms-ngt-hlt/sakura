#!/usr/bin/env python3
from datetime import datetime, timedelta
import os
import re
import sqlite3
import subprocess
import sys
import json

########################################################################
TAG_MAIN = "SiStripDetVOff_1hourDelay_v1_Validation"
TAG_REF = "SiStripDetVOff_NGTDemonstrator"
OBJ_TIPE = "SiStripDetVOff"
LS_DURATION = 23.3  # seconds
STATE_FILE = "/afs/cern.ch/user/s/sakura/uploaded_SiStripDetVOff_payloads.txt"
########################################################################

def pack(high, low):
    """Pack run,ls (both 32-bit) into a 64-bit integer."""
    return (high << 32) | low

def run_cmd(cmd):
    """Run a shell command and return stdout as text."""
    result = subprocess.run(cmd, shell=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if result.returncode != 0:
        print(f"Command failed: {cmd}")
        print(result.stderr)
    # conddb may colour its tables: strip ANSI escape codes so the parsers see plain text
    return re.sub(r"\x1b\[[0-9;]*m", "", result.stdout)

def parse_conddb_list(output):
    """Extract (timestamp, hash) pairs from conddb list output."""
    entries = []
    for line in output.splitlines():
        m = re.match(r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}).*\s([0-9a-f]{40})\s+SiStripDetVOff", line)
        if m:
            timestamp_str, payload_hash = m.groups()
            entries.append((timestamp_str, payload_hash))
        else:
            print("NO MATCH!!!")
    return entries

def parse_conddb_list_main(output):
    """
    Parse 'conddb list' output for timestamp-based IOVs.
    Returns list of tuples: (timestamp_str, since_iov, payload_hash)
    """
    entries = []
    for line in output.splitlines():
        m = re.match(
            r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}) \((\d+)\).*?([0-9a-f]{40})\s+SiStripDetVOff",
            line,
        )
        if m:
            timestamp_str, since_iov, payload_hash = m.groups()
            entries.append((timestamp_str, since_iov, payload_hash))
    return entries

def parse_conddb_list_inrun(output):
    """Parse 'conddb list' output for run-based IOVs."""
    entries = []
    for line in output.splitlines():
        # Match e.g. "398421  2025-10-24 14:13:57  7a38b1...  SiStripDetVOff"
        m = re.match(
            r"(\d+)\s+\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\s+([0-9a-f]{40})\s+SiStripDetVOff",
            line,
        )
        if m:
            run_str, payload_hash = m.groups()
            entries.append((int(run_str), payload_hash))
    return entries

def parse_conddb_list_inrunls(output):
    """Parse 'conddb list' output for run-lumi based IOVs (with packed since values)."""
    entries = []
    for line in output.splitlines():
        # Example line:
        # 398515 :   1326 (1711608891966766)  2025-10-27 16:39:52  26b2f052da7fbe7c4884d4ed875e027f9885e799  SiStripDetVOff
        m = re.match(
            r"\s*(\d+)\s*:\s*(\d+)\s*\((\d+)\)\s+\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2}(?:\.\d+)?\s+([0-9a-f]{40})\s+SiStripDetVOff",
            line,
        )
        if m:
            run_str, lumi_str, raw_since, payload_hash = m.groups()
            entries.append((int(run_str), int(lumi_str), int(raw_since), payload_hash))
    return entries

def parse_runs_old(output):
    """Parse conddb listRuns output into [(run_number, start_time, end_time, start_iov, end_iov)]"""
    runs = []
    for line in output.splitlines():
        m = re.match(r"(\d{6,})\s+(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})\.\d+\s+(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})", line)
        if m:
            run, start, end = m.groups()
            runs.append((int(run), datetime.strptime(start, "%Y-%m-%d %H:%M:%S"), datetime.strptime(end, "%Y-%m-%d %H:%M:%S")))
    return runs

from typing import List, Tuple, Optional

def parse_runs(output):
    """
    Parse `conddb listRuns` output into [(run_number, start_time, end_time)],
    where end_time is None for ongoing runs.
    """
    runs = []
    for line in output.splitlines():
        # Example lines:
        # 398599  2025-10-27 19:15:17.756000  2025-10-27 19:59:12.412000  7565982249393324032  7565993566632148992
        # 398600  2025-10-27 20:04:21.316000  on going...                 7565994893777043456  -
        m = re.match(
            r"\s*(\d+)\s+(\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2})(?:\.\d+)?\s+(\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2}|on going\.\.\.)",
            line,
            flags=re.IGNORECASE,
        )
        if not m:
            continue

        run_str, start_str, end_str = m.groups()
        run = int(run_str)

        start_time = datetime.strptime(start_str, "%Y-%m-%d %H:%M:%S")

        if end_str.lower().startswith("on"):
            end_time = None
        else:
            end_time = datetime.strptime(end_str, "%Y-%m-%d %H:%M:%S")

        runs.append((run, start_time, end_time))

    return runs

def ls_containing(timestamp, start):
    """LS (1-based) that contains the timestamp: LS1 covers [0, LS_DURATION) after the run start.
    Rounding (the old behaviour) could put a payload in the LS *before* its timestamp."""
    dt = (timestamp - start).total_seconds()
    return max(1, int(dt // LS_DURATION) + 1)

def find_run_and_ls(timestamp, runs):
    """Find the run and LS corresponding to a timestamp.

    Returns (run, ls, in_run):
    - inside a run (or after the start of an ongoing run): (run, LS containing the timestamp, True)
    - between runs: (previous run, its last LS + 1, False), so the payload is valid from the
      start of the next run. The last LS is computed from the run end time; using the LS of
      the last IOV instead (old behaviour) placed end-of-run ramp-downs in the middle of the run.
    - before every run in the list: (None, None, False)
    """
    previous = None
    for run, start, end in runs:
        if start > timestamp:
            continue
        if end is None or timestamp <= end:
            return run, ls_containing(timestamp, start), True
        if previous is None or start > previous[1]:
            previous = (run, start, end)
    if previous is None:
        return None, None, False
    run, start, end = previous
    return run, ls_containing(end, start) + 1, False

def assign_run_ls(rows, since_to_ts, runs, last_run, last_ls):
    """
    Map time-based IOVs (rows of (since, insertion_time), any order) to (run, ls).

    Every IOV is kept: the payloads of an HV ramp come a few seconds apart, so several
    can fall into the same LS, and the last one is the state that must stay valid.
    IOVs are processed in time order and an IOV whose (run, ls) is not after the previous
    one is moved to the next LS. This keeps the order of the source tag and never places an
    IOV at or before the last IOV already in the destination tag (last_run, last_ls).

    Returns (iov_map, to_delete): iov_map is {(run, ls): (since, insertion_time)} and
    to_delete lists the sinces that could not be mapped at all.
    """
    iov_map = {}
    to_delete = []
    for since_iov, insertion_time in sorted(rows):
        if since_iov not in since_to_ts:
            print(f"Skipping {since_iov}: not in mapping")
            to_delete.append(since_iov)
            continue

        ts = datetime.strptime(since_to_ts[since_iov], "%Y-%m-%d %H:%M:%S")
        run, ls, in_run = find_run_and_ls(ts, runs)
        if run is not None and not in_run:
            print(f"IOV {since_iov} is after the end of run {run}: assigned to LS {ls}")
        if run is None:
            if last_run is None:
                print(f"Skipping {since_iov}: no run found and no previous run to use")
                to_delete.append(since_iov)
                continue
            print(f"No run found for {since_iov}, assigning to last run {last_run} LS {last_ls+1}")
            run, ls = last_run, last_ls + 1
        elif last_run is not None and pack(run, ls) <= pack(last_run, last_ls):
            print(f"IOV {since_iov} maps to Run {run} LS {ls}, not after Run {last_run} LS {last_ls}:"
                  f" moved to Run {last_run} LS {last_ls+1}")
            run, ls = last_run, last_ls + 1

        iov_map[(run, ls)] = (since_iov, insertion_time)
        last_run, last_ls = run, ls

    return iov_map, to_delete

def read_last_uploaded():
    if not os.path.exists(STATE_FILE):
        return None, None

    with open(STATE_FILE, "r") as f:
        lines = [l.strip() for l in f if l.strip()]

    if not lines:
        return None, None

    last_line = lines[-1]
    idx_str, payload_hash = last_line.split()
    return int(idx_str), payload_hash

def append_current_last(iov_main):
    if not iov_main:
        return

    last_index = len(iov_main) - 1
    last_hash = iov_main[last_index][2]  # assuming (since, till, hash)

    with open(STATE_FILE, "a") as f:
        f.write(f"{last_index} {last_hash}\n")

    print(f"Recorded new last index: {last_index} ({last_hash})")

########################################################################
# --- Check that CMSSW environment is set up ---
if "CMSSW_BASE" not in os.environ:
    print("CMSSW environment not detected. Please run 'cmsenv' before executing this script.")
    sys.exit(1)
else:
    print(f"CMSSW environment detected: {os.environ['CMSSW_BASE']}")

sqlite_file = TAG_REF+".db"

# --- Step 1: remove old DB if it exists ---
if os.path.exists(sqlite_file):
    print(f"Found existing {sqlite_file}, deleting it before starting...")
    os.remove(sqlite_file)
else:
    print(f"No existing {sqlite_file} found. Proceeding.")

# Step 2: identify new payloads newer than last reference IOV

# Parse both outputs with their respective parsers
iov_main = parse_conddb_list_main(run_cmd(f"conddb --noLimit list {TAG_MAIN}"))
iov_ref = parse_conddb_list_inrunls(run_cmd(f"conddb --noLimit list {TAG_REF}"))

# Without the last IOV of the destination tag, payloads between runs cannot be placed and
# would be deleted while the state file moves on: stop (non-zero exit -> mail) instead.
if not iov_ref:
    print(f"Could not read the IOVs of {TAG_REF} (conddb failed or output not parsed), exiting.")
    sys.exit(1)

last_uploaded_index, last_uploaded_hash = read_last_uploaded()

if last_uploaded_index is None:
    #print("No state file found: taking all payloads.")
    #new_iovs = iov_main
    raise RuntimeError(
        "No state file ("+STATE_FILE+") found!!!! Do not dare to do anything!" 
    )        
else:
    print(f"Last uploaded index: {last_uploaded_index}")
    ## sanity check
    if iov_main[last_uploaded_index][2] != last_uploaded_hash:
        raise RuntimeError(
            "State file mismatch: stored hash ("+ last_uploaded_hash+") does not match main tag at that index ("+iov_main[last_uploaded_index][2]+")"
        )    
    new_iovs = iov_main[last_uploaded_index + 1:]

print(f"Found {len(new_iovs)} new payload(s) to process.")

# Step 4: get recent runs
runs_output = run_cmd("conddb listRuns --limit 500")
runs = parse_runs(runs_output)

if not new_iovs:
    print("No IOVs found to copy, exiting")
    exit(0)

if not runs:
    print("Could not read the run list (conddb listRuns failed or output not parsed), exiting.")
    sys.exit(1)

print("\nCopying all new IOVs at once...")

# Find oldest IOV
min_since = min(since_iov for _, since_iov, _ in new_iovs)
max_since = max(since_iov for _, since_iov, _ in new_iovs)

cmd = (
    f"conddb --yes copy "
    f"--destdb {sqlite_file} "
    f"--from {min_since} "
    f"--type tag "
    f"{TAG_MAIN} {TAG_REF}"
)

print(cmd)
run_cmd(cmd)

# Build mapping: SINCE -> timestamp string
since_to_ts = {}
for ts_str, since_iov, payload_hash in iov_main:
    since_to_ts[int(since_iov)] = ts_str

print(f"\nOpening {sqlite_file} for IOV conversion...")

# --- Protection ---
if not os.path.exists(sqlite_file):
    print(f"SQLite file '{sqlite_file}' not found.")
    sys.exit(1)

if os.path.getsize(sqlite_file) == 0:
    print(f"SQLite file '{sqlite_file}' is empty.")
    sys.exit(1)

conn = sqlite3.connect(sqlite_file)
cur = conn.cursor()

# Change TIME_TYPE
cur.execute("UPDATE TAG SET TIME_TYPE='Lumi' WHERE TIME_TYPE='Time';")

# --- Read SINCE values actually present in DB ---
cur.execute("SELECT SINCE FROM IOV ORDER BY SINCE;")
db_sinces = [row[0] for row in cur.fetchall()]

print("\nSINCE values found in SQLite:")
for iov in db_sinces:
    sec = iov >> 32
    nsec = iov & 0xFFFFFFFF
    dt = datetime.utcfromtimestamp(sec)
    dt_full = dt + timedelta(microseconds=nsec / 1000)
    print(f"{iov} -> {dt_full} UTC (+{nsec} ns)")

print(f"\nTotal payloads (IOVs) copied: {len(db_sinces)}")

print("\nReading IOV table...")
cur.execute("SELECT SINCE, INSERTION_TIME FROM IOV ORDER BY SINCE;")
rows = cur.fetchall()

if iov_ref:
    last_run, last_ls, _, _ = iov_ref[-1]
else:
    last_run = None
    last_ls = None

iov_map, to_delete = assign_run_ls(rows, since_to_ts, runs, last_run, last_ls)

# Delete old duplicates
print("\nDeleting IOVs that could not be mapped to a run...")
for since_iov in to_delete:
    print(f"Deleting old IOV {since_iov}")
    cur.execute("DELETE FROM IOV WHERE SINCE=?;", (since_iov,))

# Now update remaining IOVs to packed Run-LS
print("\nUpdating remaining IOVs to Run-LS...")
for (run, ls), (since_iov, _) in iov_map.items():
    packed_iov = pack(run, ls)
    print(f"Updating {since_iov} -> Run {run}, LS {ls} -> packed {packed_iov}")

    cur.execute(
        "UPDATE IOV SET SINCE=? WHERE SINCE=?;",
        (packed_iov, since_iov)
    )

conn.commit()
conn.close()

print("\nAll IOVs converted to Run-LS.")

print(f"\nTotal IOVs before cleanup: {len(rows)}")
print(f"Total IOVs removed (unmapped): {len(to_delete)}")
print(f"Total final IOVs: {len(iov_map)}")

if(len(iov_map)==0):
    print("Nothing new to upload, exiting!")
    exit(0)

# --- Final step : show the resulting IOVs using conddb ---
print("\n Listing the resulting IOVs using conddb:")
cmd = (
    f"conddb "
    f"--db "
    f"{sqlite_file} "
    f"list "
    f"{TAG_REF} "
)

print(cmd)
res = run_cmd(cmd)
print(res)

print("\n Listing the last 10 IOVs of the source using conddb:")
cmd = (
    f"conddb "
    f"list "
    f"{TAG_MAIN} | tail -11"
)

print(cmd)
res = run_cmd(cmd)
print(res)

# and now upload it!

metadata_file = f"{TAG_REF}.txt"

metadata = {
    "destinationDatabase": "oracle://cms_orcon_prod/CMS_CONDITIONS",
    "destinationTags": {TAG_REF: {}},
    "inputTag": TAG_REF,
    "since": None,
    "userText": "Periodical fill-up upload for NGT test demonstrator",
}

with open(metadata_file, "w") as f:
    json.dump(metadata, f, indent=4)

print(f"Created metadata file: {metadata_file}")

# --- Step 3: Upload the conditions ---
# Set COND_AUTH_PATH to your home directory
os.environ["COND_AUTH_PATH"] = os.path.expanduser("~")

# # (Optional) verify
print("COND_AUTH_PATH set to:", os.environ["COND_AUTH_PATH"])

print("\n Uploading conditions with uploadConditions.py...")
subprocess.run(
    ["uploadConditions.py", sqlite_file],
    check=True
)

# --- now update the state file with the last IOV
append_current_last(iov_main)

print("\n All steps completed successfully.")

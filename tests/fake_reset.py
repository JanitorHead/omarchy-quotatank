#!/usr/bin/env python3
"""Synthetic reset process for offscreen QML tests; never makes network calls. Every call is logged."""
import argparse
import json
import os
import time
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("--action")
parser.add_argument("--provider")
parser.add_argument("--account-id")
parser.add_argument("--cliproxy-url")
parser.add_argument("--cliproxy-key-file")
parser.add_argument("--target")
parser.add_argument("--credit-id")
parser.add_argument("--request-id")
args = parser.parse_args()
time.sleep(0.05)
log = Path(os.environ["QUOTATANK_RESET_LOG"])
earlier = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
with log.open("a") as output:
    output.write(json.dumps(vars(args)) + "\n")
# The real helper's argument rules: Codex only, always through the proxy.
valid = args.provider == "codex" and args.cliproxy_url is not None
if not valid:
    result = {"ok": False, "message": "Invalid reset arguments."}
elif args.action == "prepare":
    result = {"ok": True, "availableCount": 2, "target": "target", "requestId": "fixed-request",
              "credits": [{"id": "first", "title": "Full reset", "description": "Current usage limits",
                           "expiresAt": 2208988800},
                          {"id": "second", "title": "Another reset", "description": "Current usage limits",
                           "expiresAt": None}]}
else:
    sent = [call for call in earlier if call["action"] == "consume" and call["provider"] == "codex"]
    result = {"ok": False, "uncertain": True} if not sent else {"ok": True, "outcome": "already_redeemed"}
print(json.dumps(dict(result, schemaVersion=1)))

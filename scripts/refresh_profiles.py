#!/usr/bin/env python3
"""Keep the bundled fake-codesigning profiles usable.

Upstream ships nine .mobileprovision files under
build-system/fake-codesigning/profiles and commits them from time to time.
They are not real Apple profiles -- just a CMS wrapper around a plist -- but
Bazel's plisttool still parses them and refuses to build once
``ExpirationDate`` is in the past:

    ERROR: On target "@@//Telegram:BroadcastUploadExtension", provisioning
    profile ExpirationDate ("2026-10-30T17:06:30") is in the past.

The pinned upstream revision therefore stops building on a fixed date even
though nothing in the code changed. Pulling the newest copy from the upstream
branch only helps when upstream refreshed them (as of 2026-11-01 it has not).

This script does two things, in order:

1. Refresh every profile from the newest upstream branch, so we at least get
   whatever upstream last committed.
2. Rewrite the year of every ``ExpirationDate`` to 2036, in place.

Step 2 edits bytes rather than re-signing the CMS container: the date string
keeps its exact length, so every ASN.1 length prefix stays valid and the file
still decodes. The profiles carry no real signer (signerInfos is empty), which
is why a byte-level edit is enough -- plisttool only reads the payload.

Usage:
    refresh_profiles.py <telegram-ios-source-dir>
"""

import pathlib
import re
import subprocess
import sys

PROFILES = [
    "Telegram",
    "Intents",
    "NotificationContent",
    "NotificationService",
    "Share",
    "WatchApp",
    "WatchExtension",
    "Widget",
    "BroadcastUpload",
]

# Far enough out that this stops being a maintenance task, still a valid date
# plist parsers accept.
TARGET_YEAR = b"2036"
DATE_RE = re.compile(rb"(<key>ExpirationDate</key>\s*<date>)(\d{4})(-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z)")


def newest_ref(source_dir):
    for ref in ("origin/master", "origin/main", "master", "main"):
        probe = subprocess.run(
            ["git", "-C", str(source_dir), "rev-parse", "--verify", ref],
            capture_output=True,
        )
        if probe.returncode == 0:
            return ref
    return None


def main():
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    source_dir = pathlib.Path(sys.argv[1])
    profiles_dir = source_dir / "build-system/fake-codesigning/profiles"
    if not profiles_dir.is_dir():
        raise SystemExit("profiles dir not found: %s" % profiles_dir)

    ref = newest_ref(source_dir)
    refreshed = 0
    for name in PROFILES:
        target = profiles_dir / ("%s.mobileprovision" % name)
        if ref is not None:
            show = subprocess.run(
                ["git", "-C", str(source_dir), "show",
                 "%s:build-system/fake-codesigning/profiles/%s.mobileprovision" % (ref, name)],
                capture_output=True,
            )
            if show.returncode == 0 and show.stdout:
                target.write_bytes(show.stdout)
                refreshed += 1
        if not target.is_file():
            raise SystemExit("missing profile: %s" % target)

    bumped = 0
    for name in PROFILES:
        target = profiles_dir / ("%s.mobileprovision" % name)
        data = target.read_bytes()
        matches = DATE_RE.findall(data)
        if not matches:
            print("WARNING: no ExpirationDate found in %s" % target.name)
            continue
        for prefix, year, rest in matches:
            old = prefix + year + rest
            new = prefix + TARGET_YEAR + rest
            if old == new:
                continue
            if len(old) != len(new):
                raise SystemExit("date rewrite changed length in %s" % target.name)
            data = data.replace(old, new)
            bumped += 1
        target.write_bytes(data)
        current = DATE_RE.findall(target.read_bytes())
        print("%-34s expiry now %s" % (target.name, current[0][1].decode() + current[0][2].decode()))

    print("refreshed %d profile(s) from %s, rewrote %d expiry date(s)" % (refreshed, ref, bumped))


if __name__ == "__main__":
    main()

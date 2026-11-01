#!/usr/bin/env python3
"""Extend the expiry of the bundled fake-codesigning profiles and re-sign them.

Why this is needed
------------------
Upstream ships nine .mobileprovision files under
build-system/fake-codesigning/profiles. They are fake (a CMS blob around a
plist signed with build-system/fake-codesigning/certs/SelfSigned.p12), but
Bazel's plisttool still refuses to build once ExpirationDate is in the past:

    ERROR: On target "@@//Telegram:BroadcastUploadExtension", provisioning
    profile ExpirationDate ("2026-10-30T17:06:30") is in the past.

As of 2026-11-01 every profile in the pinned revision -- and in upstream
master -- expires on that date, so the pipeline stops building on a fixed day
even though no code changed.

Why not just patch the bytes
----------------------------
Because it does not work. Make.py extracts each profile with

    openssl smime -inform der -verify -noverify -in <profile>

so the signature is checked on every build. A byte-level date edit keeps the
ASN.1 structure valid but invalidates the signature, and the build dies inside
Make.py before Bazel even starts (the step prints the profile plist and exits 1).

What this script does
---------------------
1. Decode each profile to its plist payload (openssl smime -verify -noverify).
2. Rewrite the year of ExpirationDate to 2036.
3. Re-sign the payload with the repository's own self-signed identity, using
   -noverify-compatible CMS options, and write the profile back.
4. Verify the result with the exact command Make.py uses, so a broken profile
   fails here rather than three minutes into the build.

Nothing else in the payload is touched: bundle id, entitlements, team id and
DeveloperCertificates stay exactly as upstream shipped them.

Usage:
    resign_profiles.py <telegram-ios-source-dir>
"""

import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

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

TARGET_YEAR = b"2036"
DATE_RE = re.compile(
    rb"(<key>ExpirationDate</key>\s*<date>)(\d{4})(-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z)"
)


def run(args, **kwargs):
    return subprocess.run(args, capture_output=True, **kwargs)


def main():
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)

    source_dir = pathlib.Path(sys.argv[1])
    base = source_dir / "build-system/fake-codesigning"
    profiles_dir = base / "profiles"
    certs_dir = base / "certs"
    p12 = certs_dir / "SelfSigned.p12"

    if not profiles_dir.is_dir():
        raise SystemExit("profiles dir not found: %s" % profiles_dir)
    if not p12.is_file():
        raise SystemExit("self-signed identity not found: %s" % p12)

    work = pathlib.Path(tempfile.mkdtemp(prefix="resign-profiles-"))
    try:
        identity = work / "identity.pem"
        # The p12 is imported by ImportCertificates.py with an empty password,
        # so the same empty password opens it here. The container is encrypted
        # with RC2-40, which OpenSSL 3 only accepts with the legacy provider
        # loaded, while macOS's stock LibreSSL reads it directly -- try both
        # instead of guessing which openssl the runner ships.
        attempts = [
            ["-in", str(p12), "-nodes", "-passin", "pass:"],
            ["-legacy", "-in", str(p12), "-nodes", "-passin", "pass:"],
            ["-provider", "legacy", "-provider", "default", "-in", str(p12), "-nodes", "-passin", "pass:"],
        ]
        last_error = ""
        for extra in attempts:
            export = run(["openssl", "pkcs12"] + extra + ["-out", str(identity)])
            if export.returncode == 0 and identity.is_file() and b"PRIVATE KEY" in identity.read_bytes():
                print("identity exported via: openssl pkcs12 %s" % " ".join(extra[:1]))
                break
            last_error = export.stderr.decode()[:400]
        else:
            raise SystemExit("cannot read %s: %s" % (p12, last_error))

        for name in PROFILES:
            profile = profiles_dir / ("%s.mobileprovision" % name)
            if not profile.is_file():
                raise SystemExit("missing profile: %s" % profile)

            payload = work / ("%s.plist" % name)
            extract = run(["openssl", "smime", "-inform", "der", "-verify", "-noverify",
                           "-in", str(profile), "-out", str(payload)])
            if extract.returncode != 0:
                raise SystemExit("cannot decode %s: %s" % (profile.name, extract.stderr.decode()[:400]))

            data = payload.read_bytes()
            matches = DATE_RE.findall(data)
            if not matches:
                raise SystemExit("no ExpirationDate in %s" % profile.name)
            for prefix, year, rest in matches:
                data = data.replace(prefix + year + rest, prefix + TARGET_YEAR + rest)
            payload.write_bytes(data)

            signed = work / ("%s.mobileprovision" % name)
            sign = run(["openssl", "smime", "-sign", "-binary", "-nodetach",
                        "-in", str(payload), "-signer", str(identity),
                        "-inkey", str(identity), "-outform", "der", "-out", str(signed)])
            if sign.returncode != 0:
                raise SystemExit("cannot sign %s: %s" % (profile.name, sign.stderr.decode()[:400]))

            # Exactly what Make.py runs; if this fails the build would fail too.
            check = run(["openssl", "smime", "-inform", "der", "-verify", "-noverify",
                         "-in", str(signed), "-out", "/dev/null"])
            if check.returncode != 0:
                raise SystemExit("re-signed %s does not verify: %s"
                                 % (profile.name, check.stderr.decode()[:400]))

            shutil.copyfile(signed, profile)
            current = DATE_RE.findall(profile.read_bytes())
            print("%-34s expiry %s, signature verified"
                  % (profile.name, current[0][1].decode() + current[0][2].decode()))
    finally:
        shutil.rmtree(work, ignore_errors=True)

    print("re-signed %d profile(s) with a 2036 expiry" % len(PROFILES))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Apply KiteGrams branding to the pinned Telegram-iOS checkout.

Kept as explicit string surgery instead of a generated diff: the KiteGrams
patch was written against 12.9.2 and the KiteGrams build pins 13.3 for Profile
v2, so context lines moved. Each replacement asserts it matched exactly once.
"""

import pathlib
import sys

ROOT = pathlib.Path(sys.argv[1])
NETWORK = ROOT / "submodules/TelegramCore/Sources/Network/Network.swift"
BUILD = ROOT / "Telegram/BUILD"

OLD_SEED = """            let seedAddressList: [Int: [String]]

            if testingEnvironment {
                seedAddressList = [
                    1: ["149.154.175.10"],
                    2: ["149.154.167.40"],
                    3: ["149.154.175.117"]
                ]
            } else {
                seedAddressList = [
                    1: ["149.154.175.50", "2001:b28:f23d:f001::a"],
                    2: ["149.154.167.50", "95.161.76.100", "2001:67c:4e8:f002::a"],
                    3: ["149.154.175.100", "2001:b28:f23d:f003::a"],
                    4: ["149.154.167.91", "2001:67c:4e8:f004::a"],
                    5: ["149.154.171.5", "2001:b28:f23f:f005::a"]
                ]
            }
"""
OLD_SEED = OLD_SEED.replace("\n\n", "\n" + " " * 12 + "\n", 1)
NEW_SEED = """            let seedAddressList: [Int: [String]]

            // KiteGrams: bootstrap only from our own DC 2. The first
            // help.getConfig response replaces this list, so production
            // Telegram datacenters are never contacted.
            seedAddressList = [
                2: ["2.26.81.165", "kitegrams.duckdns.org"]
            ]
"""

OLD_PORT = (
    'context.setSeedAddressSetForDatacenterWithId(id, seedAddressSet: '
    'MTDatacenterAddressSet(addressList: ips.map { MTDatacenterAddress(ip: $0, '
    'port: 443, preferForMedia: false, restrictToTcp: false, cdn: false, '
    'preferForProxy: false, secret: nil) }))'
)
NEW_PORT = OLD_PORT.replace("port: 443", "port: 2398")


def replace_once(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one match, found {count}")
    return text.replace(old, new, 1)


def main() -> None:
    network = NETWORK.read_text(encoding="utf-8")
    network = replace_once(network, OLD_SEED, NEW_SEED, "Network.seedAddressList")
    network = replace_once(network, OLD_PORT, NEW_PORT, "Network.port")
    NETWORK.write_text(network, encoding="utf-8")
    print("kitegrams branding: Network.swift points to 2.26.81.165:2398")

    build = BUILD.read_text(encoding="utf-8")
    replacements = [
        ("<string>telegram</string>", "<string>kitegrams</string>", 1),
        ("<string>tg</string>", "<string>kitegrams-compat</string>", 1),
        ("<string>tonsite</string>", "<string>kitegrams-site</string>", 1),
        ("<string>Telegram</string>", "<string>KiteGrams</string>", -1),
    ]
    for old, new, expected in replacements:
        count = build.count(old)
        if expected == -1:
            if count < 1:
                raise SystemExit(f"BUILD: no match for {old}")
        elif count != expected:
            raise SystemExit(f"BUILD: expected {expected} x {old}, found {count}")
        build = build.replace(old, new)
    BUILD.write_text(build, encoding="utf-8")
    print(f"kitegrams branding: Telegram/BUILD renamed ({count} display names)")


if __name__ == "__main__":
    main()

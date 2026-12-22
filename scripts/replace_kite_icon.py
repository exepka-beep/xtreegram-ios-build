#!/usr/bin/env python3
"""Replace the app icon in an unpacked IPA with the KiteGrams logo.

Runs on the macOS runner after `ditto -x -k` and before re-zipping. The
upstream icon is an asset-catalog entry (CFBundleIconName) baked into
Assets.car, which we cannot edit here. Removing CFBundleIconName makes iOS
fall back to the loose CFBundleIconFiles PNGs, which we overwrite with the
new logo resized with `sips`.
"""

import plistlib
import subprocess
import sys
from pathlib import Path

work_dir = Path(sys.argv[1])
logo = Path(sys.argv[2])

payload = work_dir / "Payload"
app_dirs = list(payload.glob("*.app"))
if len(app_dirs) != 1:
    raise SystemExit(f"Expected exactly one .app in Payload, found: {app_dirs}")
app_dir = app_dirs[0]

# Icon sizes used by the primary icon on iPhone/iPad.
ICON_SIZES = {
    "Telegram60x60@2x.png": 120,
    "Telegram60x60@3x.png": 180,
    "Telegram76x76@2x~ipad.png": 152,
    "Telegram83.5x83.5@2x.png": 167,
}

for name, size in ICON_SIZES.items():
    target = app_dir / name
    subprocess.run(
        ["sips", "-z", str(size), str(size), str(logo), "--out", str(target)],
        check=True,
        stdout=subprocess.DEVNULL,
    )
    print(f"icon: wrote {name} ({size}x{size})")

plist_path = app_dir / "Info.plist"
with plist_path.open("rb") as f:
    data = plistlib.load(f)

for key in ("CFBundleIcons", "CFBundleIcons~ipad"):
    icons = data.get(key)
    if not isinstance(icons, dict):
        continue
    primary = icons.get("CFBundlePrimaryIcon")
    if isinstance(primary, dict):
        primary.pop("CFBundleIconName", None)
        # Base names only -- iOS picks the @2x/@3x variant automatically.
        primary["CFBundleIconFiles"] = (
            ["Telegram60x60", "Telegram76x76"]
            if key == "CFBundleIcons~ipad"
            else ["Telegram60x60"]
        )
    # Alternate icons are all Telegram's; drop them so the user's home screen
    # cannot accidentally switch back to the stock icon.
    icons.pop("CFBundleAlternateIcons", None)

with plist_path.open("wb") as f:
    plistlib.dump(data, f, sort_keys=False)

print("icon: CFBundleIconName removed, loose PNGs are now primary")

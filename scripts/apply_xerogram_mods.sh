#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 1 ]]; then
  echo "Usage: $0 <telegram-ios-source-dir>" >&2
  exit 1
fi

SOURCE_DIR="$1"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

# XeroGram pins Telegram-iOS 13.3 (the release with Profile v2), while the
# KiteGrams patch was written against 12.9.2. Branding is therefore applied as
# asserted string surgery instead of a context-based diff.
python3 "$SCRIPT_DIR/apply_xerogram_branding.py" "$SOURCE_DIR"

# Sideload workarounds inherited from the KiteGrams build. Each script fails
# loudly if its anchor no longer exists upstream.
python3 "$SCRIPT_DIR/apply_app_group_fallback.py" "$SOURCE_DIR"
python3 "$SCRIPT_DIR/apply_buildconfig_guard.py" "$SOURCE_DIR"
python3 "$SCRIPT_DIR/apply_intro_texture_guard.py" "$SOURCE_DIR"
python3 "$SCRIPT_DIR/apply_intro_disable.py" "$SOURCE_DIR"
python3 "$SCRIPT_DIR/apply_splash_auto_advance.py" "$SOURCE_DIR"
python3 "$SCRIPT_DIR/apply_graphics_probe_guard.py" "$SOURCE_DIR"
python3 "$SCRIPT_DIR/apply_clouddata_guard.py" "$SOURCE_DIR"
python3 "$SCRIPT_DIR/apply_siri_guard.py" "$SOURCE_DIR"

# XeroGram-specific features.
python3 "$SCRIPT_DIR/apply_xero_keychain_fix.py" "$SOURCE_DIR"
python3 "$SCRIPT_DIR/apply_xero_wallet.py" "$SOURCE_DIR"
python3 "$SCRIPT_DIR/apply_xero_wallet_fee.py" "$SOURCE_DIR"
python3 "$SCRIPT_DIR/apply_xero_custodial_transfer.py" "$SOURCE_DIR"
python3 "$SCRIPT_DIR/apply_xero_wallet_trace.py" "$SOURCE_DIR"
python3 "$SCRIPT_DIR/apply_xero_wallet_trace2.py" "$SOURCE_DIR"
python3 "$SCRIPT_DIR/apply_xero_wallet_diag.py" "$SOURCE_DIR"
python3 "$SCRIPT_DIR/apply_xero_snow.py" "$SOURCE_DIR"

echo "XeroGram mods applied to $SOURCE_DIR"

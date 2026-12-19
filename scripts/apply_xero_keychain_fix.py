#!/usr/bin/env python3
"""XeroGram: use the default keychain group in sideloaded IPA builds.

PasscodeCredentialStore writes wallet credential records with
kSecAttrAccessGroup = group.<bundle id>. A free Apple ID provisioning profile
has no com.apple.security.application-groups entitlement, so every keychain
call fails with errSecMissingEntitlement (-34018). That error is mapped by
walletError() to WalletError.unavailable, which is why GRAM transfers died
before wallet.sendTransfer.

XeroGram ships no extensions, so sharing a keychain group with them is not
needed. Dropping kSecAttrAccessGroup uses the app's own default keychain,
which does not require an entitlement.
"""

import pathlib
import sys

ROOT = pathlib.Path(sys.argv[1])

TARGETS = [
    (
        ROOT / "submodules/PasscodeCore/Sources/Passcode.swift",
        "        #if !os(macOS)\n"
        "        query[kSecAttrAccessGroup as String] = try account.hasPrefix(\"biometric.\") ? self.environment.privateAccessGroup() : self.environment.sharedAccessGroup()\n"
        "        #endif\n",
        "        #if !os(macOS)\n"
        "        // XeroGram: sideloaded IPA has no app-group entitlement; using\n"
        "        // kSecAttrAccessGroup fails with errSecMissingEntitlement (-34018).\n"
        "        // The default keychain group needs no entitlement.\n"
        "        #endif\n",
        "passcodeKeychain.query",
    ),
    (
        ROOT / "submodules/PasscodeCore/Sources/Passcode.swift",
        "    func query(_ account: String) throws -> [String: Any] {\n"
        "        var query: [String: Any] = [\n",
        "    func query(_ account: String) throws -> [String: Any] {\n"
        "        let query: [String: Any] = [\n",
        "passcodeKeychain.letQuery",
    ),
    (
        ROOT / "submodules/WalletContext/Sources/WalletSecurity.swift",
        "    static func keychainAccessGroup() throws -> String? {\n"
        "        #if os(macOS)\n"
        "        return nil\n"
        "        #else\n"
        "        return try PasscodeEnvironment.shared.privateAccessGroup()\n"
        "        #endif\n"
        "    }\n",
        "    static func keychainAccessGroup() throws -> String? {\n"
        "        // XeroGram: sideloaded IPA has no keychain-access-groups entitlement,\n"
        "        // so all wallet keychain access uses the default group.\n"
        "        return nil\n"
        "    }\n",
        "walletVault.keychainAccessGroup",
    ),
    (
        ROOT / "submodules/WalletContext/Sources/WalletSecurity.swift",
        "        let group = try self.keychainAccessGroup()\n",
        "        let group = self.keychainAccessGroup()\n",
        "walletVault.removeAllCaller",
    ),
    (
        ROOT / "submodules/WalletContext/Sources/WalletStorage.swift",
        "        if let group = try WalletVault.keychainAccessGroup() {\n",
        "        if let group = WalletVault.keychainAccessGroup() {\n",
        "walletStorage.baseQueryCaller",
    ),
]

MARKER = "XeroGram: sideloaded IPA has no"


def replace_once(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one match, found {count}")
    return text.replace(old, new, 1)


def main() -> None:
    for path, old, new, label in TARGETS:
        text = path.read_text(encoding="utf-8")
        if new in text:
            print(f"xerogram keychain: {label} already patched")
            continue
        text = replace_once(text, old, new, label)
        path.write_text(text, encoding="utf-8")
        print(f"xerogram keychain: {label} patched")


if __name__ == "__main__":
    main()

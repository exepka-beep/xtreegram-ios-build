#!/usr/bin/env python3
"""XeroGram diagnostic: record which guard threw WalletError.unavailable.

The send-failure alert only shows `unavailable`, which is thrown from dozens of
guards in the iOS wallet. Tag every throw site with its file/line so a single
retry on the device tells us the exact guard, without changing any error
semantics (we still throw .unavailable, we just remember where).
"""

import pathlib
import sys

ROOT = pathlib.Path(sys.argv[1])
WC = ROOT / "submodules/WalletContext/Sources"

TRACE_DECL = '''
// XeroGram diagnostic: remembers the exact guard that produced .unavailable.
// The value is only read by the send-failure alert; it never changes behavior.
public final class XeroUnavailableTrace: @unchecked Sendable {
    public static let shared = XeroUnavailableTrace()
    private let lock = NSLock()
    private var storedSite = "none"
    public var site: String {
        lock.lock()
        defer { lock.unlock() }
        return storedSite
    }
    public func record(file: String, line: Int) {
        let name = (file as NSString).lastPathComponent
        lock.lock()
        defer { lock.unlock() }
        storedSite = "\\(name):\\(line)"
    }
}

@inline(__always)
public func xeroUnavailableSite(
    _ value: WalletContext.WalletError,
    file: String = #fileID,
    line: Int = #line
) -> WalletContext.WalletError {
    XeroUnavailableTrace.shared.record(file: file, line: line)
    return value
}
'''

FILES = [
    "WalletContextImpl.swift",
    "WalletEngineRuntime.swift",
    "WalletOperations.swift",
    "WalletPendingTransferRegistration.swift",
    "WalletTransferFeeEstimate.swift",
    "WalletTransfers.swift",
]


def main() -> None:
    logger = WC / "WalletLogger.swift"
    text = logger.read_text(encoding="utf-8")
    if "XeroUnavailableTrace" not in text:
        if not text.endswith("\n"):
            text += "\n"
        text += TRACE_DECL
        logger.write_text(text, encoding="utf-8")
        print("xerogram wallet trace: helper installed")
    else:
        print("xerogram wallet trace: helper already installed")

    for name in FILES:
        path = WC / name
        text = path.read_text(encoding="utf-8")
        total = 0
        for qualified in ("WalletContext.WalletError.unavailable", "WalletError.unavailable"):
            old = "throw " + qualified
            new = "throw xeroUnavailableSite(" + qualified + ")"
            count = text.count(old)
            if count:
                text = text.replace(old, new)
                total += count
        if total:
            path.write_text(text, encoding="utf-8")
        print(f"xerogram wallet trace: {name} tagged {total} site(s)")


if __name__ == "__main__":
    main()

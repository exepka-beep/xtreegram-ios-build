#!/usr/bin/env python3
"""XeroGram diagnostic: trace untagged .unavailable conversions.

The first trace pass tagged `throw WalletError.unavailable` sites, but the alert
still showed `unavailable @ none`. That means the error was *converted* to
.unavailable by walletError()/synchronizationError() or emitted by signal()
itself. This pass records those conversion sites together with the underlying
error description, so one retry identifies the real source.
"""

import pathlib
import sys

ROOT = pathlib.Path(sys.argv[1])
WC = ROOT / "submodules/WalletContext/Sources"
LOGGER = WC / "WalletLogger.swift"
CONTEXT = WC / "WalletContext.swift"

MARKER = "XeroUnavailableTrace.shared.record("


def replace_once(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one match, found {count}")
    return text.replace(old, new, 1)


def main() -> None:
    # Extend the trace with a detail field so the alert can show the original
    # underlying error (e.g. PasscodeError.unavailable).
    logger_text = LOGGER.read_text(encoding="utf-8")
    if "storedDetail" not in logger_text:
        logger_text = replace_once(
            logger_text,
            '    private var storedSite = "none"\n',
            '    private var storedSite = "none"\n'
            '    private var storedDetail = ""\n',
            "trace.detail field",
        )
        logger_text = replace_once(
            logger_text,
            '    public var site: String {\n'
            '        lock.lock()\n'
            '        defer { lock.unlock() }\n'
            '        return storedSite\n'
            '    }\n',
            '    public var site: String {\n'
            '        lock.lock()\n'
            '        defer { lock.unlock() }\n'
            '        return storedSite.isEmpty ? storedSite : storedSite + " [\\(storedDetail)]"\n'
            '    }\n',
            "trace.site getter",
        )
        logger_text = replace_once(
            logger_text,
            '    public func record(file: String, line: Int) {\n'
            '        let name = (file as NSString).lastPathComponent\n'
            '        lock.lock()\n'
            '        defer { lock.unlock() }\n'
            '        storedSite = "\\(name):\\(line)"\n'
            '    }\n',
            '    public func record(file: String, line: Int, detail: String = "") {\n'
            '        let name = (file as NSString).lastPathComponent\n'
            '        lock.lock()\n'
            '        defer { lock.unlock() }\n'
            '        storedSite = "\\(name):\\(line)"\n'
            '        storedDetail = detail\n'
            '    }\n',
            "trace.record signature",
        )
        LOGGER.write_text(logger_text, encoding="utf-8")
        print("xerogram wallet trace2: detail field installed")

    # walletError() conversions that produce .unavailable without a throw site.
    logger_text = LOGGER.read_text(encoding="utf-8")
    replacements = [
        (
            '        default: return .unavailable\n'
            '        }\n'
            '    }\n'
            '    if let value = error as? WalletContext.WalletError { return value }\n',
            '        default:\n'
            '            XeroUnavailableTrace.shared.record(file: #fileID, line: #line, detail: String(describing: value))\n'
            '            return .unavailable\n'
            '        }\n'
            '    }\n'
            '    if let value = error as? WalletContext.WalletError { return value }\n',
            "walletError.passcode",
            'XeroUnavailableTrace.shared.record(file: #fileID, line: #line, detail: String(describing: value))\n            return .unavailable\n        }\n    }\n    if let value = error as? WalletContext.WalletError',
        ),
        (
            '        case .unavailable: return .unavailable\n'
            '        case .invalidData: return .engine("wallet-engine returned invalid resource data")\n',
            '        case .unavailable:\n'
            '            XeroUnavailableTrace.shared.record(file: #fileID, line: #line, detail: String(describing: value))\n'
            '            return .unavailable\n'
            '        case .invalidData: return .engine("wallet-engine returned invalid resource data")\n',
            "walletError.syncUnavailable",
            'case .unavailable:\n            XeroUnavailableTrace.shared.record(file: #fileID, line: #line, detail: String(describing: value))\n            return .unavailable\n        case .invalidData:',
        ),
        (
            '        case .generic: return .unavailable\n'
            '        case .network: return .network\n',
            '        case .generic:\n'
            '            XeroUnavailableTrace.shared.record(file: #fileID, line: #line, detail: String(describing: value))\n'
            '            return .unavailable\n'
            '        case .network: return .network\n',
            "walletError.operationGeneric",
            'case .generic:\n            XeroUnavailableTrace.shared.record(file: #fileID, line: #line, detail: String(describing: value))\n            return .unavailable\n        case .network:',
        ),
    ]
    for old, new, label, installed in replacements:
        if installed in logger_text:
            print(f"xerogram wallet trace2: {label} already tagged")
            continue
        logger_text = replace_once(logger_text, old, new, label)
        print(f"xerogram wallet trace2: {label} tagged")
    LOGGER.write_text(logger_text, encoding="utf-8")

    # signal() weak-self path.
    context_text = CONTEXT.read_text(encoding="utf-8")
    anchor = '            guard let self else {\n                subscriber.putError(.unavailable)\n'
    replacement = (
        '            guard let self else {\n'
        '                XeroUnavailableTrace.shared.record(file: #fileID, line: #line, detail: "signal weakSelf nil")\n'
        '                subscriber.putError(.unavailable)\n'
    )
    if "signal weakSelf nil" not in context_text:
        context_text = replace_once(context_text, anchor, replacement, "signal.weakSelf")
        CONTEXT.write_text(context_text, encoding="utf-8")
        print("xerogram wallet trace2: signal weakSelf tagged")


if __name__ == "__main__":
    main()

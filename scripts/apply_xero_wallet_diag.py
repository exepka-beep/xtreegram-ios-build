#!/usr/bin/env python3
"""Temporary diagnostic: show the exact WalletError in the send-failure alert.

XeroGram's custodial GRAM transfer is failing before wallet.sendTransfer ever
reaches the server, and the shipped UI maps every WalletError to one generic
message. Until the cause is known, append the enum case to the alert body so a
single retry on the device tells us which guard threw.
"""

import pathlib
import sys

ROOT = pathlib.Path(sys.argv[1])
SCREEN = (
    ROOT
    / "submodules/TelegramUI/Components/Wallet/WalletSendScreen/Sources/WalletSendScreen.swift"
)


def replace_once(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one match, found {count}")
    return text.replace(old, new, 1)


def main() -> None:
    text = SCREEN.read_text(encoding="utf-8")
    anchor = (
        "    controller.present(textAlertController(\n"
        "        context: context,\n"
        "        updatedPresentationData: updatedPresentationData,\n"
        "        title: title,\n"
        "        text: text,\n"
        "        actions: [TextAlertAction(type: .defaultAction, title: updatedPresentationData.initial.strings.Common_OK, action: {\n"
        "        })]\n"
        "    ), in: .window(.root))\n"
        "}\n"
    )
    replacement = (
        "    let xeroDiagnosticText: String\n"
        "    if let error {\n"
        "        if error == .unavailable {\n"
        "            xeroDiagnosticText = text + \"\\n\\n[diag: unavailable @ \\(XeroUnavailableTrace.shared.site)]\"\n"
        "        } else {\n"
        "            xeroDiagnosticText = text + \"\\n\\n[diag: \\(String(describing: error))]\"\n"
        "        }\n"
        "    } else {\n"
        "        xeroDiagnosticText = text\n"
        "    }\n"
        "    controller.present(textAlertController(\n"
        "        context: context,\n"
        "        updatedPresentationData: updatedPresentationData,\n"
        "        title: title,\n"
        "        text: xeroDiagnosticText,\n"
        "        actions: [TextAlertAction(type: .defaultAction, title: updatedPresentationData.initial.strings.Common_OK, action: {\n"
        "        })]\n"
        "    ), in: .window(.root))\n"
        "}\n"
    )
    text = replace_once(text, anchor, replacement, "walletPresentTransferError")

    phase_anchor = "                guard case let .wallet(info) = state.phase else {\n"
    phase_replacement = (
        "                guard case let .wallet(info) = state.phase else {\n"
        "                    XeroUnavailableTrace.shared.record(file: #fileID, line: #line)\n"
    )
    text = replace_once(text, phase_anchor, phase_replacement, "walletSendNoWalletPhase")
    SCREEN.write_text(text, encoding="utf-8")
    print("xerogram wallet: transfer error diagnostics installed")


if __name__ == "__main__":
    main()

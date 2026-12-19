#!/usr/bin/env python3
"""XeroGram: skip wallet-engine fee preview for the custodial GRAM wallet.

previewSend() emulates a real TON transfer and needs an on-chain wallet state.
XeroGram keeps the balance in telesrv's own ledger, so the emulation fails and
the send screen reports `unavailable` before wallet.sendTransfer is reached.
Use a fixed nominal fee for display and let the server validate the amount.
"""

import pathlib
import sys

ROOT = pathlib.Path(sys.argv[1])
WC = ROOT / "submodules/WalletContext/Sources"


def replace_once(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one match, found {count}")
    return text.replace(old, new, 1)


def main() -> None:
    estimate = WC / "WalletTransferFeeEstimate.swift"
    text = estimate.read_text(encoding="utf-8")
    if "xerogramCustodial" in text:
        print("xerogram wallet fee: already patched")
    else:
        anchor = "            guard case .wallet = self.currentState.phase else { throw WalletContext.WalletError.unavailable }\n"
        replacement = anchor + """            if WalletContext.xerogramCustodial {
                // XeroGram: the balance lives in telesrv's ledger, not on TON.
                // wallet-engine cannot emulate this transfer, so previewSend
                // would fail before wallet.sendTransfer is ever called.
                return WalletContext.TransferFeeEstimate(fee: 5_000_000)
            }
"""
        text = replace_once(text, anchor, replacement, "estimateTransferFee.custodial")
        estimate.write_text(text, encoding="utf-8")
        print("xerogram wallet fee: estimateTransferFee stub installed")

    operations = WC / "WalletOperations.swift"
    text = operations.read_text(encoding="utf-8")
    fees_anchor = """            let feesAreCovered = WalletContext.useWalletTransferApi && allowsGasless
                && !WalletContext.isSelfTransfer(recipient: resolved.address, walletAddress: info.address)
                && WalletContext.isGaslessEligible(amount: resolved.amount, gaslessInfo: self.currentState.gaslessInfo.currentValue, minimumAmount: self.transferGaslessMinAmount)
"""
    fees_replacement = """            let feesAreCovered = WalletContext.xerogramCustodial || (WalletContext.useWalletTransferApi && allowsGasless
                && !WalletContext.isSelfTransfer(recipient: resolved.address, walletAddress: info.address)
                && WalletContext.isGaslessEligible(amount: resolved.amount, gaslessInfo: self.currentState.gaslessInfo.currentValue, minimumAmount: self.transferGaslessMinAmount))
"""
    if "let feesAreCovered = WalletContext.xerogramCustodial" not in text:
        text = replace_once(text, fees_anchor, fees_replacement, "prepareTransfer.custodialFeesCovered")

    anchor = """            let fee: Int64
            let expiresAt: Int32
            if WalletContext.useWalletTransferApi, !resolvedSendAll, canUseEstimatedFee,
"""
    replacement = """            let fee: Int64
            let expiresAt: Int32
            if WalletContext.xerogramCustodial, let estimatedFee, estimatedFee >= 0 {
                fee = estimatedFee
                expiresAt = Int32(clamping: Int64(currentWalletTimestamp()) + 300)
            } else if WalletContext.useWalletTransferApi, !resolvedSendAll, canUseEstimatedFee,
"""
    if "if WalletContext.xerogramCustodial, let estimatedFee" in text:
        print("xerogram wallet fee: prepareTransfer already patched")
    else:
        text = replace_once(text, anchor, replacement, "prepareTransfer.custodialFee")
        operations.write_text(text, encoding="utf-8")
        print("xerogram wallet fee: prepareTransfer estimated-fee path installed")


if __name__ == "__main__":
    main()

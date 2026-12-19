#!/usr/bin/env python3
"""XeroGram: don't wait for an on-chain seqno on the custodial ledger.

After the first successful transfer the client keeps the submission record in
`.pending` forever: there is no on-chain seqno to reconcile and no
"pending:<id>" transaction in wallet.getTransactions. Every later transfer
then sits in waitForPreviousWalletTransfer() and the UI shows "Processing".

The telesrv ledger is authoritative, so skip the chain reconciliation and mark
the submission consumed as soon as the RPC answer arrives.
"""

import pathlib
import sys

ROOT = pathlib.Path(sys.argv[1])
WT = ROOT / "submodules/WalletContext/Sources/WalletTransfers.swift"


def replace_once(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one match, found {count}")
    return text.replace(old, new, 1)


def main() -> None:
    text = WT.read_text(encoding="utf-8")

    wait_anchor = (
        "    func waitForPreviousWalletTransfer(wallet: WalletInfo, generation: UInt64, operationId: UUID, expiresAt: Int32, requireAuthorizationAvailable: Bool = true, allowResolvedWithoutChainCheck: Bool = false) async throws -> UInt32? {\n"
        "        let startedAt = ProcessInfo.processInfo.systemUptime\n"
    )
    wait_new = (
        "    func waitForPreviousWalletTransfer(wallet: WalletInfo, generation: UInt64, operationId: UUID, expiresAt: Int32, requireAuthorizationAvailable: Bool = true, allowResolvedWithoutChainCheck: Bool = false) async throws -> UInt32? {\n"
        "        if WalletContext.xerogramCustodial {\n"
        "            // XeroGram: balances live in telesrv's ledger. There is no on-chain\n"
        "            // seqno to reconcile, so waiting for a previous transfer never ends.\n"
        "            return nil\n"
        "        }\n"
        "        let startedAt = ProcessInfo.processInfo.systemUptime\n"
    )
    if "XeroGram: balances live in telesrv's ledger" not in text:
        text = replace_once(text, wait_anchor, wait_new, "waitForPreviousWalletTransfer.custodial")
        print("xerogram custodial transfer: chain wait skipped")

    consume_anchor = (
        "        let finalTransaction = accepted.status == .confirmed && candidate?.status == .failed ? nil : candidate\n"
    )
    consume_new = (
        "        if WalletContext.xerogramCustodial {\n"
        "            // The RPC answer is the receipt on the custodial ledger; nothing\n"
        "            // else will arrive to resolve the submission.\n"
        "            self.markWalletTransferConsumed(pending.id, successful: true)\n"
        "        }\n"
        "        let finalTransaction = accepted.status == .confirmed && candidate?.status == .failed ? nil : candidate\n"
    )
    if "The RPC answer is the receipt on the custodial ledger" not in text:
        text = replace_once(text, consume_anchor, consume_new, "submitTransferData.custodialConsume")
        print("xerogram custodial transfer: submission consumed on RPC answer")

    WT.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()

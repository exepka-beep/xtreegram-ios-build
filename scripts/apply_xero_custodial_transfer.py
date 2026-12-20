#!/usr/bin/env python3
"""XeroGram: treat the custodial ledger RPC answer as the transfer receipt.

The telesrv ledger is authoritative and has no on-chain seqno. Two things went
wrong with the stock Telegram-iOS flow:

1. waitForPreviousWalletTransfer() waited forever for a previous submission to
   be reconciled on chain, so every transfer after the first sat at "Processing".
2. wallet.sendTransfer returns no on-chain `transfer`, so submitTransferData()
   marked the submission `.submissionUnknown` and the UI showed
   "The transfer may have been sent. Don't send it again ...".

Fix both, and also neutralize the same status if it was persisted before this
patch (or restored after a restart).
"""

import pathlib
import sys

ROOT = pathlib.Path(sys.argv[1])
WT = ROOT / "submodules/WalletContext/Sources/WalletTransfers.swift"
GAS = ROOT / "submodules/WalletContext/Sources/WalletGasless.swift"
SEND_SCREEN = ROOT / "submodules/TelegramUI/Components/Wallet/WalletSendScreen/Sources/WalletSendScreen.swift"


def replace_once(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one match, found {count}")
    return text.replace(old, new, 1)


def patch_wallet_transfers() -> None:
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

    # The RPC answer must count as a confirmed receipt, never as "unknown".
    phase_anchor = (
        "            phase: self.transferSubmissions.entries[pending.id]?.confirmed == true ? .confirmed : (transfer == nil ? .submissionUnknown : .submitted),\n"
    )
    phase_new = (
        "            phase: WalletContext.xerogramCustodial ? .confirmed : (self.transferSubmissions.entries[pending.id]?.confirmed == true ? .confirmed : (transfer == nil ? .submissionUnknown : .submitted)),\n"
    )
    if "WalletContext.xerogramCustodial ? .confirmed : (self.transferSubmissions" not in text:
        text = replace_once(text, phase_anchor, phase_new, "submitTransferData.custodialPhase")
        print("xerogram custodial transfer: RPC answer treated as confirmed")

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

    # A pending transfer restored from disk used to become "submissionUnknown".
    restart_anchor = (
        "    return acceptedWalletTransferSubmission(\n"
        "        pending: pending, messageHash: nil, phase: .submissionUnknown, acceptedAt: pending.createdAt\n"
        "    ) ?? pending\n"
    )
    restart_new = (
        "    if WalletContext.xerogramCustodial {\n"
        "        return acceptedWalletTransferSubmission(\n"
        "            pending: pending, messageHash: nil, phase: .confirmed, acceptedAt: pending.createdAt\n"
        "        ) ?? pending\n"
        "    }\n"
        "    return acceptedWalletTransferSubmission(\n"
        "        pending: pending, messageHash: nil, phase: .submissionUnknown, acceptedAt: pending.createdAt\n"
        "    ) ?? pending\n"
    )
    if "walletPendingTransferAfterRestart().custodial" not in text:
        text = replace_once(text, restart_anchor, restart_new, "walletPendingTransferAfterRestart.custodial")
        text = text.replace(
            "    if WalletContext.xerogramCustodial {\n        return acceptedWalletTransferSubmission(\n",
            "    // XeroGram: walletPendingTransferAfterRestart().custodial\n"
            "    if WalletContext.xerogramCustodial {\n        return acceptedWalletTransferSubmission(\n",
            1,
        )
        print("xerogram custodial transfer: restored pending treated as confirmed")

    # The stock seqno guard loops forever on staleSequenceNumber for a ledger
    # wallet: there is no on-chain seqno, so every later send sat at "Processing".
    stale_anchor = (
        "            let previous = self.transferSubmissions.current(recordId: preparedData.recordId, walletAddress: walletAddress)\n"
        "            guard preparedData.data.seqno >= (minimumSeqno ?? 0),\n"
        "                  previous == nil || (previous!.resolution != .pending && UInt64(preparedData.data.seqno) >= previous!.minimumSeqno) else {\n"
        "                throw WalletTransferSubmissionError.staleSequenceNumber\n"
        "            }\n"
    )
    stale_new = (
        "            let previous = self.transferSubmissions.current(recordId: preparedData.recordId, walletAddress: walletAddress)\n"
        "            if !WalletContext.xerogramCustodial {\n"
        "                guard preparedData.data.seqno >= (minimumSeqno ?? 0),\n"
        "                      previous == nil || (previous!.resolution != .pending && UInt64(preparedData.data.seqno) >= previous!.minimumSeqno) else {\n"
        "                    throw WalletTransferSubmissionError.staleSequenceNumber\n"
        "                }\n"
        "            }\n"
    )
    if "if !WalletContext.xerogramCustodial {\n                guard preparedData.data.seqno" not in text:
        text = replace_once(text, stale_anchor, stale_new, "prepareTransferSubmission.custodialNoSeqno")
        print("xerogram custodial transfer: stale seqno guard skipped")

    # A custodial pending has no transaction hash, so reconciliation never
    # removes it once the server transaction arrives. Keep it out of the list
    # from the start: the ledger transaction is the only authoritative row.
    append_anchor = (
        "        self.trackWalletTransferResolution(accepted, receivedAt: receivedAt)\n"
        "        var values = self.currentState.pendingTransfers.filter { $0.id != accepted.id }\n"
        "        values.append(accepted)\n"
    )
    append_new = (
        "        self.trackWalletTransferResolution(accepted, receivedAt: receivedAt)\n"
        "        var values = self.currentState.pendingTransfers.filter { $0.id != accepted.id }\n"
        "        if !WalletContext.xerogramCustodial {\n"
        "            values.append(accepted)\n"
        "        }\n"
    )
    if "if !WalletContext.xerogramCustodial {\n            values.append(accepted)" not in text:
        text = replace_once(text, append_anchor, append_new, "submitTransferData.custodialNoPending")
        print("xerogram custodial transfer: accepted transfer not kept as pending")

    WT.write_text(text, encoding="utf-8")


def patch_gasless_restore() -> None:
    text = GAS.read_text(encoding="utf-8")
    anchor = (
        "    func restorePendingTransfers(generation: UInt64) async {\n"
        "        guard !Task.isCancelled, !self.isShutdown, self.activationGeneration == generation else { return }\n"
    )
    new = (
        "    func restorePendingTransfers(generation: UInt64) async {\n"
        "        guard !Task.isCancelled, !self.isShutdown, self.activationGeneration == generation else { return }\n"
        "        if WalletContext.xerogramCustodial && !self.currentState.pendingTransfers.isEmpty {\n"
        "            self.replaceState(\n"
        "                phase: self.currentState.phase, balance: self.currentState.balance,\n"
        "                transactions: self.currentState.transactions, pendingTransfers: [],\n"
        "                activeOperation: self.currentState.activeOperation\n"
        "            )\n"
        "            return\n"
        "        }\n"
    )
    if "XeroGram: custodial pending transfers are not restored" not in text:
        text = replace_once(text, anchor, new, "restorePendingTransfers.custodial")
        text = text.replace(
            "        if WalletContext.xerogramCustodial && !self.currentState.pendingTransfers.isEmpty {\n",
            "        // XeroGram: custodial pending transfers are not restored\n"
            "        if WalletContext.xerogramCustodial && !self.currentState.pendingTransfers.isEmpty {\n",
            1,
        )
        print("xerogram custodial transfer: stale pending transfers dropped on restart")
    GAS.write_text(text, encoding="utf-8")


def patch_send_screen() -> None:
    text = SEND_SCREEN.read_text(encoding="utf-8")
    anchor = (
        "            case let .success(pending):\n"
        "                if pending.status == .submissionUnknown, !self.observationStopped {\n"
        "                    self.submissionUnknownController = walletPresentSubmissionUnknown(on: presenter, context: self.context, updatedPresentationData: self.updatedPresentationData)\n"
        "                }\n"
    )
    new = (
        "            case let .success(pending):\n"
        "                if pending.status == .submissionUnknown, !self.observationStopped {\n"
        "                    if WalletContext.xerogramCustodial {\n"
        "                        // XeroGram: the ledger already accepted the transfer.\n"
        "                        self.dismissSubmissionUnknown()\n"
        "                    } else {\n"
        "                        self.submissionUnknownController = walletPresentSubmissionUnknown(on: presenter, context: self.context, updatedPresentationData: self.updatedPresentationData)\n"
        "                    }\n"
        "                }\n"
    )
    if "XeroGram: the ledger already accepted the transfer" not in text:
        text = replace_once(text, anchor, new, "presentResultIfReady.custodial")
        print("xerogram send screen: submissionUnknown warning suppressed")
    SEND_SCREEN.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    patch_wallet_transfers()
    patch_gasless_restore()
    patch_send_screen()

#!/usr/bin/env python3
"""RushGram uses ledger receipts. A lost reply leaves the outcome unknown."""
import pathlib
import sys

ROOT = pathlib.Path(sys.argv[1])
WT = ROOT / "submodules/WalletContext/Sources/WalletTransfers.swift"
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
        "            phase: WalletContext.xerogramCustodial && response != nil ? .confirmed : (self.transferSubmissions.entries[pending.id]?.confirmed == true ? .confirmed : (transfer == nil ? .submissionUnknown : .submitted)),\n"
    )
    if "WalletContext.xerogramCustodial && response != nil ? .confirmed : (self.transferSubmissions" not in text:
        text = replace_once(text, phase_anchor, phase_new, "submitTransferData.custodialPhase")
        print("xerogram custodial transfer: RPC answer treated as confirmed")

    consume_anchor = (
        "        let finalTransaction = accepted.status == .confirmed && candidate?.status == .failed ? nil : candidate\n"
    )
    consume_new = (
        "        if WalletContext.xerogramCustodial, response != nil {\n"
        "            if candidate?.status == .failed {\n"
        "                self.markWalletTransferConsumed(pending.id, successful: false)\n"
        "                throw WalletSendTransferError.sendFailed\n"
        "            }\n"
        "            // The RPC answer is the receipt on the custodial ledger; nothing\n"
        "            // else will arrive to resolve the submission.\n"
        "            self.markWalletTransferConsumed(pending.id, successful: true)\n"
        "        }\n"
        "        let finalTransaction = accepted.status == .confirmed && candidate?.status == .failed ? nil : candidate\n"
    )
    if "The RPC answer is the receipt on the custodial ledger" not in text:
        text = replace_once(text, consume_anchor, consume_new, "submitTransferData.custodialConsume")
        print("xerogram custodial transfer: submission consumed on RPC answer")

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
        "        if !WalletContext.xerogramCustodial || accepted.status == .submissionUnknown {\n"
        "            values.append(accepted)\n"
        "        }\n"
    )
    if "if !WalletContext.xerogramCustodial || accepted.status == .submissionUnknown {\n            values.append(accepted)" not in text:
        text = replace_once(text, append_anchor, append_new, "submitTransferData.custodialNoPending")
        print("xerogram custodial transfer: accepted transfer not kept as pending")

    WT.write_text(text, encoding="utf-8")


def patch_transfer_errors():
    core = ROOT / "submodules/TelegramCore/Sources/TelegramEngine/Wallet/Wallet.swift"
    original = core.read_text(encoding="utf-8")
    anchor = 'case "WALLET_TRANSFER_SEND_FAILED":'
    cases = 'case "WALLET_TRANSFER_SEND_FAILED", "WALLET_TRANSFER_DISABLED", "WALLET_TRANSFER_AUTH_REQUIRED", "TMP_PASSWORD_INVALID", "BALANCE_TOO_LOW", "USER_ID_INVALID", "USER_IS_BLOCKED", "INPUT_REQUEST_INVALID":'
    core.write_text(replace_once(original, anchor, cases, "wallet transfer errors"), encoding="utf-8")


if __name__ == "__main__":
    patch_transfer_errors()
    patch_wallet_transfers()

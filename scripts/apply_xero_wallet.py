#!/usr/bin/env python3
"""Make XeroGram's custodial GRAM transfers work in the iOS wallet.

telesrv keeps the wallet key and balance in its own ledger. There is no
recovery phrase for the client to export, and wallet-engine cannot sign a real
BOC. The server's wallet.sendTransfer accepts a compact JSON intent instead
(the web client already uses it), so this patch:

  * marks the custodial wallet as signable, otherwise every send guard exits;
  * skips wallet-engine's secret-based prepareTransfer;
  * sends the same version-2 JSON envelope the web client sends.

Each replacement asserts it matched exactly once, so a future upstream bump
fails loudly instead of producing a build that silently cannot send.
"""

import pathlib
import sys

ROOT = pathlib.Path(sys.argv[1])
WC = ROOT / "submodules/WalletContext/Sources/WalletContext.swift"
WCI = ROOT / "submodules/WalletContext/Sources/WalletContextImpl.swift"
WO = ROOT / "submodules/WalletContext/Sources/WalletOperations.swift"
WT = ROOT / "submodules/WalletContext/Sources/WalletTransfers.swift"


def replace_once(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one match, found {count}")
    return text.replace(old, new, 1)


def main() -> None:
    wc = WC.read_text(encoding="utf-8")
    wc = replace_once(
        wc,
        "    static let useWalletTransferApi = true\n",
        "    static let useWalletTransferApi = true\n"
        "    // XeroGram: the server holds the wallet key, so the client never\n"
        "    // signs a BOC. It posts a JSON intent through wallet.sendTransfer.\n"
        "    public static let xerogramCustodial = true\n",
        "WalletContext.xerogramCustodial",
    )
    WC.write_text(wc, encoding="utf-8")

    wci = WCI.read_text(encoding="utf-8")
    wci = replace_once(
        wci,
        "                canSign: activation.canSign\n",
        "                canSign: WalletContext.xerogramCustodial || activation.canSign\n",
        "WalletContextImpl.canSign",
    )
    WCI.write_text(wci, encoding="utf-8")

    # WalletOperations.installRuntimeActivation builds the runtime WalletInfo
    # used after wallet creation/import/backup. It must agree with
    # WalletContextImpl.activateWallet, otherwise canSign flips back to false
    # and every send guard rejects the custodial wallet.
    wo = WO.read_text(encoding="utf-8")
    wo = replace_once(
        wo,
        "            canSign: activation.canSign\n",
        "            canSign: WalletContext.xerogramCustodial || activation.canSign\n",
        "WalletOperations.canSign",
    )
    WO.write_text(wo, encoding="utf-8")

    wt = WT.read_text(encoding="utf-8")
    init_anchor = (
        "    init(prepared: WalletEngineFFI.PreparedTransfer, includeInternalBoc: Bool) throws {\n"
        "        self.normal = try Self.decodeBoc(prepared.externalBoc)\n"
        "        self.gasless = includeInternalBoc ? try Self.decodeBoc(prepared.internalBoc) : nil\n"
        "    }\n"
    )
    wt = replace_once(
        wt,
        init_anchor,
        init_anchor
        + "\n    // XeroGram: the server takes a JSON intent, not a signed BOC.\n"
        "    init(normal: Data, gasless: Data? = nil) {\n"
        "        self.normal = normal\n"
        "        self.gasless = gasless\n"
        "    }\n",
        "WalletTransferData.raw init",
    )

    prepare_anchor = (
        "            let preparedData = try await self.runtime.prepareTransfer(\n"
        "                operationId: prepared.id,\n"
        "                intent: intent,\n"
        "                gaslessMessages: gaslessMessages\n"
        "            )\n"
    )
    prepare_new = (
        "            let preparedData: (recordId: String, data: WalletEngineFFI.PreparedTransfer)\n"
        "            if WalletContext.xerogramCustodial {\n"
        "                // No local secret exists on a custodial wallet. Fabricate the\n"
        "                // preparation record with harmless placeholders; the server\n"
        "                // only checks the idempotency random_id and the JSON body.\n"
        "                preparedData = (recordId: \"xerogram-custodial\", data: WalletEngineFFI.PreparedTransfer(\n"
        "                    operationId: pending.id,\n"
        "                    externalBoc: \"\",\n"
        "                    internalBoc: \"\",\n"
        "                    seqno: 0,\n"
        "                    validUntil: UInt64(max(0, self.transferSubmissionClock.now()) + 300)\n"
        "                ))\n"
        "            } else {\n"
        + prepare_anchor.replace(
            "            let preparedData = try await self.runtime.prepareTransfer(\n",
            "            preparedData = try await self.runtime.prepareTransfer(\n",
        )
        + "            }\n"
    )
    wt = replace_once(wt, prepare_anchor, prepare_new, "beginWalletApiSubmission.prepare")

    data_anchor = (
        "            let data = try WalletTransferData(\n"
        "                prepared: preparedData.data,\n"
        "                includeInternalBoc: gaslessMessages != nil || (allowsGasless\n"
        "                    && prepared.amount >= self.transferGaslessMinAmount\n"
        "                    && !WalletContext.isSelfTransfer(recipient: prepared.recipient, walletAddress: walletAddress))\n"
        "            )\n"
    )
    data_new = (
        "            let data: WalletTransferData\n"
        "            if WalletContext.xerogramCustodial {\n"
        "                let recipientAddress = WalletContext.transferRecipient(from: pending.recipient)?.address ?? pending.recipient\n"
        "                let intent: [String: Any] = [\n"
        "                    \"version\": 2,\n"
        "                    \"recipient_user_id\": 0,\n"
        "                    \"recipient_address\": recipientAddress,\n"
        "                    \"random_id\": randomId,\n"
        "                    \"amount_nanoton\": pending.amount,\n"
        "                    \"comment\": pending.comment ?? \"\",\n"
        "                    \"tmp_password\": \"\"\n"
        "                ]\n"
        "                guard JSONSerialization.isValidJSONObject(intent),\n"
        "                      let json = try? JSONSerialization.data(withJSONObject: intent, options: []) else {\n"
        "                    throw WalletSendTransferError.invalidData\n"
        "                }\n"
        "                data = WalletTransferData(normal: json)\n"
        "            } else {\n"
        + data_anchor.replace(
            "            let data = try WalletTransferData(\n",
            "            data = try WalletTransferData(\n",
        )
        + "            }\n"
    )
    wt = replace_once(wt, data_anchor, data_new, "beginWalletApiSubmission.data")
    WT.write_text(wt, encoding="utf-8")
    print("xerogram wallet: custodial JSON transfer intent installed")


if __name__ == "__main__":
    main()

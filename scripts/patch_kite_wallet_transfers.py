from pathlib import Path
import sys

root = Path(sys.argv[1])
base = root / "submodules/TelegramUI/Components/Wallet"


def patch(path, replacements):
    source = path.read_text(encoding="utf-8")
    for before, after in replacements:
        if source.count(before) != 1:
            raise RuntimeError(f"Unexpected source in {path}: {before.strip()}")
        source = source.replace(before, after, 1)
    path.write_text(source, encoding="utf-8")


wallet = base / "WalletScreen/Sources/WalletScreen.swift"
patch(wallet, [
    ("            guard let walletInfo = self.walletInfo else {\n                self.routeToSend(address: address)",
     "            if address == nil {\n                self.routeToSend(address: nil)\n                return\n            }\n            guard let walletInfo = self.walletInfo else {\n                self.routeToSend(address: address)"),
])

screen = base / "WalletSendScreen/Sources/WalletSendScreen.swift"
patch(screen, [
    ("        private let signingAccessDisposable = MetaDisposable()\n",
     """        private let signingAccessDisposable = MetaDisposable()
        private var pendingKiteTransfer: (peerId: EnginePeer.Id, amount: Int64, comment: String, randomId: Int64)?
"""),
    ("            self.finishOpening(animated: true)\n            guard let feeRequest = self.currentFeeRequest else { return }",
     """            if let peer = component.peer, peer.id.namespace == Namespaces.Peer.CloudUser {
                self.sendKiteGrams(component: component, peer: peer)
                return
            }
            self.finishOpening(animated: true)
            guard let feeRequest = self.currentFeeRequest else { return }"""),
    ("        private func updateFeePreparation() {\n",
     "        private func updateFeePreparation() {\n            if let peer = self.component?.peer, peer.id.namespace == Namespaces.Peer.CloudUser { return }\n"),
    ("        private var feeDisplayState: WalletSendFeeDisplayState {\n",
     "        private var feeDisplayState: WalletSendFeeDisplayState {\n            if let peer = self.component?.peer, peer.id.namespace == Namespaces.Peer.CloudUser { return .hidden }\n"),
    ("        /// A send while transfers are faked (`walletFakesTransfers`): the form shows its progress as a send does, then\n        /// closes as after a registered transfer, with nothing sent.\n        private func sendFake(component: WalletSendScreenComponent) {",
     """        private func sendKiteGrams(component: WalletSendScreenComponent, peer: EnginePeer) {
            guard peer.id != component.context.account.peerId,
                  let controller = self.environment?.controller() as? WalletSendScreen else {
                self.presentTransferError(.invalidAddress)
                return
            }
            guard !self.commentEncrypted else {
                self.presentTransferError(.commentEncryptionRecipientUnavailable)
                return
            }
            let amount = self.amount
            let comment = self.comment ?? ""
            let randomId: Int64
            if let pending = self.pendingKiteTransfer, pending.peerId == peer.id,
               pending.amount == amount && pending.comment == comment {
                randomId = pending.randomId
            } else {
                randomId = Int64.random(in: 1 ... Int64.max)
                self.pendingKiteTransfer = (peer.id, amount, comment, randomId)
            }
            self.finishOpening(animated: true)
            self.isSubmittingTransfer = true
            self.amountField.endEditing(true)
            self.requestUpdate(transition: .immediate)
            self.signingAccessDisposable.set(performWalletAuthorizedOperation(
                context: component.context,
                updatedPresentationData: self.currentPresentationData(for: component),
                present: { [weak controller] alert in
                    controller?.present(alert, in: .window(.root))
                },
                operation: { password -> Signal<WalletSendTransferResult, WalletContext.WalletError> in
                    guard let password else { return .fail(.requestPassword) }
                    return component.context.engine.auth.requestTemporaryTwoStepPasswordToken(
                        password: password, period: 60, requiresBiometrics: false
                    )
                    |> mapError { error -> WalletContext.WalletError in
                        switch error {
                        case .invalidPassword: return .invalidPassword
                        default: return .network
                        }
                    }
                    |> mapToSignal { token -> Signal<WalletSendTransferResult, WalletContext.WalletError> in
                        guard let payload = try? JSONSerialization.data(withJSONObject: [
                            "version": 1,
                            "recipient_user_id": peer.id.id._internalGetInt64Value(),
                            "random_id": randomId,
                            "amount_nanoton": amount,
                            "comment": comment,
                            "tmp_password": token.token.base64EncodedString()
                        ]) else { return .fail(.unavailable) }
                        return component.context.engine.wallet.sendTransfer(
                            dataNormal: payload, recipientPeerId: peer.id, randomId: randomId
                        )
                        |> mapError { _ -> WalletContext.WalletError in .network }
                    }
                },
                next: { [weak self, weak controller] _ in
                    guard let self, let controller else { return }
                    self.isSubmittingTransfer = false
                    self.pendingKiteTransfer = nil
                    self.closeAfterTransferRegistration(nil, component: component, controller: controller)
                },
                failed: { [weak self] error in
                    guard let self else { return }
                    self.isSubmittingTransfer = false
                    self.requestUpdate(transition: .immediate)
                    if error != .authorizationCancelled {
                        self.presentTransferError(error)
                    }
                }
            ))
        }

        /// A send while transfers are faked (`walletFakesTransfers`): the form shows its progress as a send does, then
        /// closes as after a registered transfer, with nothing sent.
        private func sendFake(component: WalletSendScreenComponent) {"""),
])

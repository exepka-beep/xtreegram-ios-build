from pathlib import Path
import sys


root = Path(sys.argv[1])


def patch(path, edits):
    text = path.read_text(encoding="utf-8")
    for old, new in edits:
        if text.count(old) != 1:
            raise RuntimeError(f"Unexpected source in {path}: {old.strip()}")
        text = text.replace(old, new, 1)
    path.write_text(text, encoding="utf-8")


payments = root / "submodules/TelegramCore/Sources/TelegramEngine/Payments"
patch(payments / "StarGifts.swift", [
    ("""func _internal_withdrawStarGift(account: Account, reference: StarGiftReference, keepOnProfile: Bool, password: String?) -> Signal<Never, WithdrawStarGiftError> {
    return _internal_performStarGiftWithdrawalRequest(account: account, reference: reference, password: password, request: { starGift, temporaryPassword in
        var flags: Int32 = 0""",
     """func _internal_withdrawStarGift(account: Account, reference: StarGiftReference, keepOnProfile: Bool, password: String?, returnLocalWalletGift: Bool = false) -> Signal<Never, WithdrawStarGiftError> {
    return _internal_performStarGiftWithdrawalRequest(account: account, reference: reference, password: password, request: { starGift, temporaryPassword in
        var flags: Int32 = returnLocalWalletGift ? (1 << 1) : 0"""),
])
patch(payments / "TelegramEnginePayments.swift", [
    ("""        public func depositStarGift(peerId: EnginePeer.Id, slug: String, hideSender: Bool) -> Signal<StarGiftDepositPayload, DepositStarGiftError> {""",
     """        public func returnLocalWalletGift(slug: String, password: String?) -> Signal<Never, WithdrawStarGiftError> {
            return _internal_withdrawStarGift(account: self.account, reference: .slug(slug: slug), keepOnProfile: false, password: password, returnLocalWalletGift: true)
        }

        public func depositStarGift(peerId: EnginePeer.Id, slug: String, hideSender: Bool) -> Signal<StarGiftDepositPayload, DepositStarGiftError> {"""),
])

wallet = root / "submodules/TelegramUI/Components/Wallet/WalletCollectibleScreen/Sources/WalletCollectibleScreen.swift"
patch(wallet, [
    ("""        private func openMenu(sourceView: UIView) {""",
     """        private let returnWalletGiftDisposable = MetaDisposable()
        private var returningWalletGift = false

        private func returnWalletGift(slug: String) {
            guard !self.returningWalletGift, let component = self.component,
                  let controller = self.environment?.controller() as? WalletCollectibleScreen,
                  component.collectible.address.hasPrefix("kite-gift:") else {
                return
            }
            let context = component.context
            let data = context.sharedContext.currentPresentationData.with { $0 }
            self.returningWalletGift = true
            self.returnWalletGiftDisposable.set(performWalletAuthorizedOperation(
                context: context,
                present: { [weak controller] alert in controller?.present(alert, in: .window(.root)) },
                operation: { password -> Signal<Bool, WalletContext.WalletError> in
                    let operation = context.engine.payments.returnLocalWalletGift(slug: slug, password: password)
                    |> mapError { error -> WalletContext.WalletError in
                        switch error {
                        case .requestPassword: return .requestPassword
                        case .invalidPassword: return .invalidPassword
                        case .twoStepAuthMissing: return .twoStepAuthMissing
                        case let .twoStepAuthTooFresh(value): return .passwordTooFresh(value)
                        case let .authSessionTooFresh(value): return .sessionTooFresh(value)
                        default: return .unavailable
                        }
                    }
                    return Signal { subscriber in
                        return operation.start(error: { error in
                            subscriber.putError(error)
                        }, completed: {
                            subscriber.putNext(true)
                            subscriber.putCompletion()
                        })
                    }
                },
                next: { [weak self, weak controller] _ in
                    self?.returningWalletGift = false
                    context.walletContext?.refreshKiteWalletCollections()
                    controller?.present(UndoOverlayController(presentationData: data,
                        content: .info(title: nil, text: data.strings.Gift_MoveToGifts_Success, timeout: nil, customUndoText: nil),
                        elevatedLayout: false, animateInAsReplacement: false, action: { _ in false }), in: .current)
                    self?.close()
                },
                failed: { [weak self, weak controller] error in
                    self?.returningWalletGift = false
                    guard error != .authorizationCancelled else { return }
                    let message = walletAuthorizationErrorMessage(error, strings: data.strings)
                    controller?.present(textAlertController(context: context, title: message?.title,
                        text: message?.text ?? data.strings.Wallet_NetworkError,
                        actions: [TextAlertAction(type: .defaultAction, title: data.strings.Common_OK, action: {})],
                        parseMarkdown: true), in: .window(.root))
                }
            ))
        }

        private func openMenu(sourceView: UIView) {"""),
    ("""            if component.collectible.kind == .gift, let slug = component.collectible.giftSlug {
                let link =""",
     """            if component.collectible.kind == .gift, let slug = component.collectible.giftSlug {
                if component.collectible.address.hasPrefix("kite-gift:") {
                    items.append(.action(ContextMenuActionItem(
                        text: environment.strings.Gift_MoveToGifts_Title,
                        icon: { theme in generateTintedImage(image: UIImage(bundleImageName: "Chat/Context Menu/Replace"), color: theme.contextMenu.primaryColor) },
                        action: { [weak self, weak controller] _, dismiss in
                            dismiss(.default)
                            let context = component.context
                            controller?.present(textAlertController(context: context, title: environment.strings.Gift_MoveToGifts_Title,
                                text: environment.strings.Gift_MoveToGifts_Text,
                                actions: [
                                    TextAlertAction(type: .genericAction, title: environment.strings.Common_Cancel, action: {}),
                                    TextAlertAction(type: .defaultAction, title: environment.strings.Common_OK, action: { [weak self] in self?.returnWalletGift(slug: slug) })
                                ], parseMarkdown: true), in: .window(.root))
                        }
                    )))
                }
                let link ="""),
    ("""        deinit {
            self.giftDisposable.dispose()""",
     """        deinit {
            self.returnWalletGiftDisposable.dispose()
            self.giftDisposable.dispose()"""),
])
wallet_context = root / "submodules/WalletContext/Sources/WalletContext.swift"
patch(wallet_context, [
    ("""    public func beginCollectiblesScreenUpdates() -> Disposable {""",
     """    public func refreshKiteWalletCollections() {
        self.updateScreenDemand { $0.collectiblesOpenRevision &+= 1 }
        Task { await self.impl.refreshCard() }
    }

    public func beginCollectiblesScreenUpdates() -> Disposable {"""),
])

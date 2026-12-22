from pathlib import Path
import sys
root=Path(sys.argv[1])
engine=root/"submodules/TelegramCore/Sources/TelegramEngine/Wallet/WalletNfts.swift"
screen=root/"submodules/TelegramUI/Components/Wallet/WalletCollectibleScreen/Sources/WalletCollectibleScreen.swift"
s=engine.read_text(encoding="utf-8")
assert s.count("func _internal_getWalletNfts(")==1 and "public func xeroReturnWalletGift" not in s
engine.write_text(s+'''
public func xeroReturnWalletGift(account: Account, address: String) -> Signal<Bool, WalletGetNftsError> {
    guard address.hasPrefix("xero-gift:") else { return .fail(.generic) }
    return account.network.request(Api.functions.payments.depositStarGift(flags: 0, peer: .inputPeerSelf, slug: address), automaticFloodWait: false)
    |> mapError { _ -> WalletGetNftsError in .generic }
    |> map { _ in true }
}
''',encoding="utf-8")
s=screen.read_text(encoding="utf-8")
anchor="    private func openTransfer(_ collectible: WalletContext.Collectible) {"
assert s.count(anchor)==1
s=s.replace(anchor,anchor+'''
        if collectible.address.hasPrefix("xero-gift:") {
            guard self.isScreenVisible else { return }
            let strings = self.walletPresentationData.initial.strings
            self.present(textAlertController(
                context: self.accountContext,
                updatedPresentationData: self.walletPresentationData,
                title: "Вернуть NFT в профиль",
                text: "Подарок исчезнет из коллекции кошелька и с карточки.",
                actions: [
                    TextAlertAction(type: .genericAction, title: strings.Common_Cancel, action: {}),
                    TextAlertAction(type: .defaultAction, title: "Вернуть", action: { [weak self] in
                        guard let self else { return }
                        let _ = (xeroReturnWalletGift(account: self.accountContext.account, address: collectible.address)
                        |> deliverOnMainQueue).startStandalone(next: { [weak self] _ in
                            self?.dismiss()
                        }, error: { [weak self] _ in
                            guard let self else { return }
                            self.present(textAlertController(
                                context: self.accountContext,
                                updatedPresentationData: self.walletPresentationData,
                                title: nil,
                                text: "Не удалось вернуть NFT. Обнови коллекцию и проверь подарок.",
                                actions: [TextAlertAction(type: .defaultAction, title: strings.Common_OK, action: {})]
                            ), in: .window(.root))
                        })
                    })
                ]
            ), in: .window(.root))
            return
        }''')
screen.write_text(s,encoding="utf-8")

def replace_once(path, before, after):
    source = path.read_text(encoding="utf-8")
    if source.count(before) != 1:
        raise RuntimeError(f"Unexpected source in {path}")
    path.write_text(source.replace(before, after, 1), encoding="utf-8")


gift_view = root / "submodules/TelegramUI/Components/Gifts/GiftViewScreen/Sources/GiftViewScreen.swift"
replace_once(
    gift_view,
    "                let transferController = self.context.sharedContext.makePremiumGiftController(context: context, source: .starGiftTransfer(birthdays, reference, gift, transferStars, arguments.canExportDate, showSelf), completion: { peerIds in",
    """                var canExportDate = arguments.canExportDate
                if canExportDate == nil, WalletContext.xerogramCustodial,
                   arguments.peerId == context.account.peerId,
                   gift.owner?.peerId == context.account.peerId,
                   context.walletContext?.stateValue.walletAddress != nil {
                    canExportDate = 0
                }
                let transferController = self.context.sharedContext.makePremiumGiftController(context: context, source: .starGiftTransfer(birthdays, reference, gift, transferStars, canExportDate, showSelf), completion: { peerIds in""",
)

coordinator = root / "submodules/TelegramUI/Components/Wallet/WalletScreen/Sources/WalletGiftStickerCoordinator.swift"
replace_once(
    coordinator,
    """    fileprivate func styleAvailability(_ gift: WalletContext.Collectible) -> StyleAvailability {
        guard let context = self.context else { return .unavailable }""",
    """    fileprivate func styleAvailability(_ gift: WalletContext.Collectible) -> StyleAvailability {
        if gift.address.hasPrefix("xero-gift:") {
            guard let unique = gift.nft?.gift,
                  ["plush pepe", "resistance dog"].contains(unique.title.lowercased()) else { return .restricted }
            for case let .backdrop(name, _, _, _, _, _, _) in unique.attributes {
                if name.lowercased() == "black" { return .allowed }
            }
            return .restricted
        }
        guard let context = self.context else { return .unavailable }""",
)

replace_once(
    gift_view,
    "        func transferGift() {",
    """        func canMoveGiftToXeroWallet(_ gift: StarGift.UniqueGift) -> Bool {
            guard WalletContext.xerogramCustodial,
                  case let .profileGift(peerId, profileGift) = self.subject,
                  peerId == self.context.account.peerId, profileGift.reference != nil,
                  gift.hostPeerId == nil, !self.isMyWalletGift(gift),
                  self.context.walletContext?.stateValue.walletAddress != nil else {
                return false
            }
            return gift.owner == nil || gift.owner?.peerId == peerId
        }

        func moveGiftToXeroWallet() {
            guard let arguments = self.subject.arguments, case let .unique(gift) = arguments.gift,
                  self.canMoveGiftToXeroWallet(gift), let reference = arguments.reference,
                  let address = self.context.walletContext?.stateValue.walletAddress,
                  let controller = self.getController() as? GiftViewScreen else {
                return
            }
            let context = self.context
            let currentTime = Int32(CFAbsoluteTimeGetCurrent() + kCFAbsoluteTimeIntervalSince1970)
            let availableAt = max(arguments.canTransferDate ?? 0, arguments.canExportDate ?? 0)
            controller.dismissAllTooltips()
            if availableAt > currentTime {
                let presentation = context.sharedContext.currentPresentationData.with { $0 }
                let date = stringForFullDate(timestamp: availableAt, strings: presentation.strings, dateTimeFormat: presentation.dateTimeFormat)
                controller.present(textAlertController(
                    context: context,
                    title: presentation.strings.Gift_Transfer_Unavailable_Title,
                    text: presentation.strings.Gift_Transfer_Unavailable_Text(date).string,
                    actions: [TextAlertAction(type: .defaultAction, title: presentation.strings.Common_OK, action: {})],
                    parseMarkdown: true
                ), in: .window(.root))
                return
            }

            let profileGiftsContext = controller.profileGiftsContext
            let alert = giftMoveToWalletAlertController(context: context, address: address) { [weak controller] in
                guard let controller else { return }
                requestGiftMoveToWallet(context: context, reference: reference, withdraw: profileGiftsContext.map { gifts in
                    return { reference, password in
                        gifts.withdrawStarGift(reference: reference, keepOnProfile: false, password: password)
                    }
                }, present: { [weak controller] alert in
                    controller?.present(alert, in: .window(.root))
                }, completion: { [weak controller] in
                    let navigationController = controller?.navigationController as? NavigationController
                    controller?.dismissAnimated()
                    if let navigationController {
                        Queue.mainQueue().after(0.4) {
                            presentGiftMovedToast(context: context, navigationController: navigationController, gift: gift, toWallet: true)
                        }
                    }
                })
            }
            controller.present(alert, in: .window(.root))
        }

        func transferGift() {""",
)
replace_once(
    gift_view,
    """                        var buttonsCount = 1
                        if canTransfer {""",
    """                        let canMoveToWallet = state.canMoveGiftToXeroWallet(uniqueGift)
                        canTransfer = canTransfer || canMoveToWallet
                        var buttonsCount = 1
                        if canTransfer {""",
)
replace_once(
    gift_view,
    """                                    title: strings.Gift_View_Header_Transfer,
                                    buttonColor: buttonColor,
                                    iconName: "Premium/Collectible/Transfer",
                                    isLocked: isMyHostedUniqueGift && !isMyWalletGift,
                                    action: { [weak state] in
                                        state?.transferGift()
                                    }""",
    """                                    title: canMoveToWallet ? strings.Gift_Transfer_MoveToWallet : strings.Gift_View_Header_Transfer,
                                    buttonColor: buttonColor,
                                    iconName: "Premium/Collectible/Transfer",
                                    isLocked: isMyHostedUniqueGift && !isMyWalletGift,
                                    action: { [weak state] in
                                        if canMoveToWallet {
                                            state?.moveGiftToXeroWallet()
                                        } else {
                                            state?.transferGift()
                                        }
                                    }""",
)

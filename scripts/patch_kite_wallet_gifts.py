from pathlib import Path
import sys

root = Path(sys.argv[1])
def replace_once(path, before, after):
    source = path.read_text(encoding="utf-8")
    if source.count(before) != 1:
        raise RuntimeError(f"Unexpected source in {path}")
    path.write_text(source.replace(before, after, 1), encoding="utf-8")


gift_view = root / "submodules/TelegramUI/Components/Gifts/GiftViewScreen/Sources/GiftViewScreen.swift"
move_alert = root / "submodules/TelegramUI/Components/Gifts/GiftViewScreen/Sources/GiftMoveAlertController.swift"
replace_once(move_alert, "keepOnProfile: false, password: password", "keepOnProfile: true, password: password")

replace_once(
    gift_view,
    "        func transferGift() {",
    """        func canMoveGiftToKiteWallet(_ gift: StarGift.UniqueGift) -> Bool {
            guard case let .profileGift(peerId, profileGift) = self.subject,
                  peerId == self.context.account.peerId, profileGift.reference != nil,
                  gift.hostPeerId == nil, !self.isMyWalletGift(gift),
                  self.context.walletContext?.stateValue.walletAddress != nil else {
                return false
            }
            return gift.owner == nil || gift.owner?.peerId == peerId
        }

        func moveGiftToKiteWallet() {
            guard let arguments = self.subject.arguments, case let .unique(gift) = arguments.gift,
                  self.canMoveGiftToKiteWallet(gift), let reference = arguments.reference,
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
                        gifts.withdrawStarGift(reference: reference, keepOnProfile: true, password: password)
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
    """                        let canMoveToWallet = state.canMoveGiftToKiteWallet(uniqueGift)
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
                                            state?.moveGiftToKiteWallet()
                                        } else {
                                            state?.transferGift()
                                        }
                                    }""",
)

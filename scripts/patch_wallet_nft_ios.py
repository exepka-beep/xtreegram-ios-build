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

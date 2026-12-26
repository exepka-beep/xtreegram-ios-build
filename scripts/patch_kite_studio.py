from pathlib import Path
import sys
import shutil

root = Path(sys.argv[1])
def edit(file, *pairs):
    text = file.read_text(encoding="utf-8")
    for old, new in pairs:
        if text.count(old) != 1:
            raise RuntimeError(f"{file} ({text.count(old)}) {old[:90]}")
        text = text.replace(old, new)
    file.write_text(text, encoding="utf-8")

ui = root / "submodules/TelegramUI/Components"
profile, wallet = Path(__file__).with_name("KiteStudio.swift").read_text(encoding="utf-8").split("// WALLET_MODULE")
profile += "\n" + Path(__file__).with_name("KiteEditor.swift").read_text(encoding="utf-8")
header = ui / "PeerInfo/PeerInfoScreen/Sources/PeerInfoHeaderNode.swift"
edit(header,
    ("final class PeerInfoHeaderNode: ASDisplayNode {","final class PeerInfoHeaderNode: ASDisplayNode {\n    private let kiteStudio = KiteProfileStudio()"),
    ("        return resolvedHeight", r"""        if let peer, case .user = peer {
            let studioId = peer.id.toInt64()
            self.kiteStudio.open = { [weak self] in
                guard let self, var controller = self.view.window?.rootViewController else { return }
                while let presented = controller.presentedViewController { controller = presented }
                if #available(iOS 13.0, *) {
                    let editor = KiteEditor(context: self.context, name: titleStringText) { [weak self] in
                        self?.kiteStudio.fetch()
                    }
                    controller.present(UINavigationController(rootViewController: editor), animated: true)
                }
            }
            self.kiteStudio.place(id: studioId, host: self.view, background: self.backgroundBannerView,
                title: self.titleNodeContainer.view, original: self.titleNode.view,
                text: titleStringText, frame: rawTitleFrame.offsetBy(dx: 0, dy: titleOffset),
                status: rawSubtitleFrame.offsetBy(dx: 0, dy: titleOffset), avatar: apparentAvatarFrame, headerHeight: apparentBackgroundHeight,
                show: !self.isAvatarExpanded && !state.isEditing && !isSearching && titleCollapseFraction < 0.2 && !isMediaOnly,
                edit: peer.id == self.context.account.peerId && (self.isSettings || self.isMyProfile))
        }
        return resolvedHeight"""))
with header.open("a", encoding="utf-8") as f:
    f.write("\n"+profile)
card = ui / "Wallet/WalletCardComponent/Sources/WalletCardComponent.swift"
edit(card, ("private let foregroundView = UIControl()", """private let foregroundView = UIControl()
        private let kiteStudio = KiteWalletStudio()
        public func bindKiteOwner(_ id: Int64) {
            self.kiteStudio.bind(id, view: self.foregroundView)
        }"""))
with card.open("a", encoding="utf-8") as f:
    f.write("\n"+wallet)
for screen, owner in [("PeerWalletScreen","component.peer.id"),("WalletScreen","component.context.account.peerId")]:
    anchor = "if let cardView = self.card.view {"
    edit(ui / f"Wallet/{screen}/Sources/{screen}.swift", (anchor, anchor+f"\n                (cardView as? WalletCardComponent.View)?.bindKiteOwner({owner}.toInt64())"))

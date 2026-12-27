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
# A normal profile always opens with its round avatar. The user can still tap to expand.
edit(header.with_name("PeerInfoProfileItems.swift"),
    ("    isMyProfile: Bool\n) -> [(AnyHashable, [PeerInfoScreenItem])]", "    isMyProfile: Bool,\n    kiteTags: [String] = []\n) -> [(AnyHashable, [PeerInfoScreenItem])]"),
    ("        if let mainUsername = user.addressName {", """        if !kiteTags.isEmpty {
            items[currentPeerInfoSection]!.append(PeerInfoScreenLabeledValueItem(
                id: "kiteProfileTags", label: "Теги", text: kiteTags.joined(separator: "  ·  "),
                textBehavior: .multiLine(maxLines: 100, enabledEntities: []), action: nil,
                requestLayout: { animated in interaction.requestLayout(animated) }
            ))
        }
        if let mainUsername = user.addressName {"""))
edit(header.with_name("PeerInfoScreen.swift"),
    ("isOpenedFromChat: self.isOpenedFromChat, isMyProfile: self.isMyProfile)",
     "isOpenedFromChat: self.isOpenedFromChat, isMyProfile: self.isMyProfile, kiteTags: self.headerNode.kiteProfileTags)"),
    ("self.avatarInitiallyExpanded = avatarInitiallyExpanded",
     "self.avatarInitiallyExpanded = peerId.namespace == Namespaces.Peer.CloudUser ? false : avatarInitiallyExpanded"))
edit(header,
    ("var titleAccessibilityText = titleStringText", """if self.kiteStudio.hasNameFrame && !self.isAvatarExpanded {
            let reserved: CGFloat = (isPremium || isVerified || isFake) ? 160 : 124
            titleConstrainedSize.width = min(titleConstrainedSize.width, max(52, width - stripLeft - stripRight - reserved))
        }
        var titleAccessibilityText = titleStringText"""),
    ("final class PeerInfoHeaderNode: ASDisplayNode {","final class PeerInfoHeaderNode: ASDisplayNode {\n    private let kiteStudio = KiteProfileStudio()\n    var kiteProfileTags: [String] { self.kiteStudio.tags }"),
    ("        return resolvedHeight", r"""        if let peer, case .user = peer {
            let studioId = peer.id.id._internalGetInt64Value()
            self.kiteStudio.relayout = { [weak self] in self?.requestUpdateLayout?(false) }
            self.kiteStudio.open = { [weak self] in
                guard let self, var controller = self.view.window?.rootViewController else { return }
                while let presented = controller.presentedViewController { controller = presented }
                if #available(iOS 13.0, *) {
                    let editor = KiteEditor(context: self.context, name: titleStringText) { [weak self] style in
                        self?.kiteStudio.showSaved(style)
                    }
                    controller.present(UINavigationController(rootViewController: editor), animated: true)
                }
            }
            let visibleAvatar = apparentAvatarFrame.insetBy(dx: apparentAvatarFrame.width * (1 - avatarScale) / 2, dy: apparentAvatarFrame.height * (1 - avatarScale) / 2)
            let studioTitle = rawTitleFrame.insetBy(dx: rawTitleFrame.width * (1 - titleScale) / 2, dy: 0).offsetBy(dx: 0, dy: titleOffset + apparentTitleLockOffset)
            self.kiteStudio.place(id: studioId, context: self.context, host: self.view, background: self.backgroundBannerView,
                title: self.titleNodeContainer.view, original: self.titleNode.view,
                text: titleStringText, frame: studioTitle,
                avatar: visibleAvatar, headerHeight: apparentBackgroundHeight,
                show: !self.isAvatarExpanded && !state.isEditing && !isSearching && titleCollapseFraction < 0.90 && !displayStandardTitle && !isMediaOnly,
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
    edit(ui / f"Wallet/{screen}/Sources/{screen}.swift", (anchor, anchor+f"\n                (cardView as? WalletCardComponent.View)?.bindKiteOwner({owner}.id._internalGetInt64Value())"))

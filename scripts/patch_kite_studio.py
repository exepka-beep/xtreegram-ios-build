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
# Account settings use PeerInfoScreen, while the actual self and peer pages both
# use ProfileScreen (Profile v2) with a different layout and its own scrolling.
v2 = ui / "PeerInfo/ProfileScreen/Sources"
helpers = profile.split("private final class KiteProfileStudio:",1)[0]
gradient = "    private func gradient(" + profile.split("    private func gradient(",1)[1].split("    func showSaved",1)[0]
studio_v2 = Path(__file__).with_name("KiteProfileV2.swift").read_text(encoding="utf-8")
view = v2 / "ProfileHeaderView.swift"
edit(view,
    ("import Foundation\n", "import Foundation\nimport SwiftSignalKit\n"),
    ("    let avatarContainer = ContextControllerSourceView()", """    let avatarContainer = ContextControllerSourceView()
    let kite = KiteV2Studio()"""),
    ("        self.addSubview(self.avatarContainer)", """        self.addSubview(self.avatarContainer)
        self.addSubview(self.kite.ring)
        self.addSubview(self.kite.ribbon)"""),
    ("    static func nameLines(snapshot: ProfileSnapshot, maxWidth: CGFloat) -> ProfileNameLines {", """    func kiteNameLines(snapshot: ProfileSnapshot, width: CGFloat, band: CGFloat) -> ProfileNameLines {
        guard self.kite.hasNameStyle else {
            return ProfileHeaderView.nameLines(snapshot: snapshot, maxWidth: width)
        }
        let rooms = ProfileHeaderView.markRooms(snapshot)
        let limit = max(24.0, min(width, band - (self.kite.hasFrame ? 122.0 : 32.0)) - rooms.left - rooms.right)
        let attributes = ProfileHeaderView.nameAttributes(color: .white)
        var title = snapshot.title
        if ProfileHeaderView.measure(title, attributes: attributes) > limit {
            var low = 0
            var high = title.count
            while low < high {
                let middle = (low + high + 1) / 2
                if ProfileHeaderView.measure(String(title.prefix(middle)) + "…", attributes: attributes) <= limit {
                    low = middle
                } else {
                    high = middle - 1
                }
            }
            title = String(title.prefix(low)) + "…"
        }
        return ProfileNameLines(lines: [.init(text: title, width: ProfileHeaderView.measure(title, attributes: attributes))])
    }

    static func nameLines(snapshot: ProfileSnapshot, maxWidth: CGFloat) -> ProfileNameLines {"""),
    ("        var nameAccessibilityLabel = snapshot.title", """        self.kite.drawName(in: self.nameContent, label: self.nameLabels.first, line: nameLines.lines.first?.text ?? "")
        var nameAccessibilityLabel = snapshot.title"""),
    ("        let statusRest = rest.statusFrame", """        var decoratedBounds = self.nameContainer.frame
        for icon in [self.verificationMark.view, self.statusMark.view, self.badge.view] {
            if let icon, !icon.isHidden, icon.superview === self, icon.alpha > 0.05 {
                decoratedBounds = decoratedBounds.union(icon.frame)
            }
        }
        self.kite.place(avatar: self.avatarContainer, title: self.nameContainer, text: decoratedBounds,
                        width: self.bounds.width, alpha: self.nameContent.alpha * searchAlpha,
                        hidden: self.hidesTitleForSearch || self.hidesAvatarForPhoto || self.hidesAvatarForStories)
        let statusRest = rest.statusFrame"""))
with view.open("a", encoding="utf-8") as f:
    f.write("\n" + helpers + "\n" + studio_v2.replace("    // KITE_GRADIENT", gradient.rstrip()) + "\n")

screen = v2 / "ProfileScreenComponent.swift"
edit(screen,
    ("            self.scrollView.addSubview(self.photoView)", """            self.scrollView.addSubview(self.headerView.kite.banner)
            self.headerView.kite.updated = { [weak self] in
                self?.state?.updated(transition: .immediate)
            }
            self.scrollView.addSubview(self.photoView)"""),
    ("            self.subscribeToStoriesIfNeeded(component: component)", """            self.headerView.kite.bind(context: component.context, peer: component.data?.peer)
            self.subscribeToStoriesIfNeeded(component: component)"""),
    ("if profileStartsExpanded(avatarInitiallyExpanded: controller.avatarInitiallyExpanded, hasPhoto: hasPhoto, fits: fits) {",
     "if !self.headerView.kite.hasUser && profileStartsExpanded(avatarInitiallyExpanded: controller.avatarInitiallyExpanded, hasPhoto: hasPhoto, fits: fits) {"),
    (r"let infoRowHeights = self.infoCardView.measure(rows: infoRows.map(\.row),", r"""var displayedRows = infoRows.map(\.row)
                let kiteTags = self.headerView.kite.tags
                if !kiteTags.isEmpty && !snapshot.isMediaOnly {
                    let text = kiteTags.joined(separator: "  ·  ")
                    let tagRow = ProfileInfoCardView.Row(
                        id: "kiteProfileTags", label: "Теги",
                        value: NSAttributedString(string: text, attributes: ProfileInfoCardView.valueAttributes(color: ProfileInfoCardView.Colors.textSentinels.value)),
                        accessibilityLabel: "Теги, " + text
                    )
                    let insertion = displayedRows.firstIndex(where: { $0.id == "phone" }).map { $0 + 1 } ?? 0
                    displayedRows.insert(tagRow, at: insertion)
                }
                let infoRowHeights = self.infoCardView.measure(rows: displayedRows,"""),
    ("let nameLines = ProfileHeaderView.nameLines(snapshot: snapshot, maxWidth: profileHeaderLayout(input).nameMaxWidth)",
     "let nameLines = self.headerView.kiteNameLines(snapshot: snapshot, width: profileHeaderLayout(input).nameMaxWidth, band: bandWidth)"),
    ("                if let gradient, case let .colorful(backdrop) = look {\n                    let status = profileStatusColor(backdrop)", """                if self.headerView.kite.colored && !self.isEditing && !snapshot.isMediaOnly {
                    colors = ProfileHeaderView.Colors(name: .white, status: UIColor(white: 1.0, alpha: 0.9), premiumBadge: .white, levelBackground: .white, levelForeground: .black, pillFill: UIColor(white: 0.0, alpha: 0.32), pillText: .white, pillIcon: .white)
                    ink = .white
                } else if let gradient, case let .colorful(backdrop) = look {
                    let status = profileStatusColor(backdrop)"""),
    ("                let bandMinY = layout.buttonFrames.map(\\.minY).min() ?? layout.contentBottom", """                let coverEnd = layout.leadingCardFrames.first?.minY ?? layout.cardFrame?.minY ?? layout.contentBottom
                self.headerView.kite.layoutBackdrop(width: availableSize.width, height: coverEnd, hidden: self.isEditing || snapshot.isMediaOnly)
                let bandMinY = layout.buttonFrames.map(\\.minY).min() ?? layout.contentBottom"""),
    ("                self.headerView.isHidden = true", """                self.headerView.isHidden = true
                self.headerView.kite.banner.isHidden = true"""))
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

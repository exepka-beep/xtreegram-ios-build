// ProfileScreen is a separate module from the account settings header.
// The background scrolls with the page below the cards; ornaments move with native views.
final class KiteV2Studio {
    let banner = UIImageView()
    let ring = UIImageView()
    let ribbon = UIImageView()
    private let tint = CAGradientLayer()
    private let dim = CALayer()
    private let ink = CAGradientLayer()
    private let inkMask = UILabel()
    private var context: AccountContext?
    private var owner: Int64 = 0
    private var revision = 0
    private var timer: Foundation.Timer?
    private var request: Disposable?
    private var art = [String:String]()
    private var gradientValue = ""
    private var backgroundValue = ""
    private(set) var tags = [String]()
    var updated: (() -> Void)?
    var hasFrame: Bool { !(art["name"] ?? "").isEmpty }
    var hasInk: Bool { !gradientValue.isEmpty }
    var colored: Bool { banner.image != nil || tint.colors != nil }
    var hasNameStyle: Bool { hasFrame || hasInk }
    var hasUser: Bool { owner > 0 }

    init() {
        for v in [banner,ring,ribbon] {
            v.isUserInteractionEnabled = false
            v.isAccessibilityElement = false
            v.isHidden = true
        }
        banner.contentMode = .scaleAspectFill
        banner.clipsToBounds = true
        ring.contentMode = .scaleAspectFit
        ribbon.contentMode = .scaleToFill
        banner.layer.addSublayer(tint)
        banner.layer.addSublayer(dim)
        dim.backgroundColor = UIColor(white: 0.0, alpha: 0.36).cgColor
        inkMask.textAlignment = .center
        inkMask.lineBreakMode = .byTruncatingTail
        ink.mask = inkMask.layer
    }
    deinit {
        request?.dispose()
        timer?.invalidate()
    }
    func bind(context: AccountContext, peer: EnginePeer?) {
        let id: Int64
        if let peer, case .user = peer {
            id = peer.id.id._internalGetInt64Value()
        } else {
            id = 0
        }
        guard owner != id || self.context == nil else { return }
        self.context = context
        owner = id
        revision += 1
        request?.dispose()
        timer?.invalidate()
        clear()
        guard id > 0 else { return }
        fetch()
        timer = Foundation.Timer.scheduledTimer(withTimeInterval: 45, repeats: true) { [weak self] _ in
            guard let self, self.banner.window != nil else { return }
            self.fetch()
        }
    }
    private func clear() {
        art.removeAll()
        tags = []
        gradientValue = ""
        backgroundValue = ""
        for v in [ring,ribbon,banner] { v.image = nil; v.isHidden = true }
        for layer in [ink,tint] { layer.removeAllAnimations(); layer.colors = nil }
        ink.isHidden = true
    }
    private func fetch() {
        guard let context, owner > 0 else { return }
        revision += 1
        let version = revision
        request?.dispose()
        let signal = context.engine.messages.invokeBotCustomMethod(botId: context.account.peerId,
            method: "kite.profile.studio.v1", params: "{\"op\":\"profile\",\"peer\":\(owner)}")
        request = (signal |> deliverOnMainQueue).start(next: { [weak self] value in
            guard let self, self.revision == version else { return }
            if let data = (try? JSONSerialization.jsonObject(with: Data(value.utf8))) as? [String:Any], data["error"] == nil {
                self.apply(data)
            } else {
                self.retry(version)
            }
        }, error: { [weak self] _ in self?.retry(version) })
    }
    private func retry(_ version: Int) {
        guard revision == version, let url = URL(string: "https://kitegrams.duckdns.org/studio/profile/\(owner)") else { return }
        URLSession.shared.dataTask(with: url) { [weak self] data, response, _ in
            guard (response as? HTTPURLResponse)?.statusCode == 200, let data,
                  let object = (try? JSONSerialization.jsonObject(with: data)) as? [String:Any] else { return }
            DispatchQueue.main.async {
                guard let self, self.revision == version else { return }
                self.apply(object)
            }
        }.resume()
    }
    private func redraw() {
        DispatchQueue.main.async { [weak self] in self?.updated?() }
    }
    private func apply(_ data: [String:Any]) {
        guard let context else { return }
        let nextTags = data["tags"] as? [String] ?? []
        let nextInk = data["gradient"] as? String ?? ""
        let nextBackground = data["background"] as? String ?? ""
        var needsLayout = tags != nextTags
        tags = nextTags
        if nextInk != gradientValue {
            gradientValue = nextInk
            gradient(ink,nextInk)
            needsLayout = true
        }
        if nextBackground != backgroundValue {
            backgroundValue = nextBackground
            gradient(tint,nextBackground)
            needsLayout = true
        }
        for (key,view) in [("avatar",ring),("name",ribbon),("banner",banner)] {
            let url = data[key] as? String ?? ""
            if art[key] == url && (view.image != nil || url.isEmpty) { continue }
            art[key] = url
            view.image = nil
            needsLayout = true
            guard !url.isEmpty else { continue }
            KiteImages.load(url, context: context) { [weak self,weak view] image in
                guard let self, self.art[key] == url else { return }
                view?.image = key == "name" ? KiteFrameLayout.ribbon(image) : image
                self.redraw()
            }
        }
        if needsLayout { redraw() }
    }
    func layoutBackdrop(width: CGFloat, height: CGFloat, hidden: Bool) {
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        banner.frame = CGRect(x: 0, y: 0, width: width, height: max(0,height))
        banner.isHidden = hidden || !colored
        dim.frame = banner.bounds
        tint.frame = banner.bounds
        tint.isHidden = banner.image != nil
        CATransaction.commit()
    }
    func drawName(in content: UIView, label: UIView?, line: String) {
        if ink.superlayer == nil { content.layer.addSublayer(ink) }
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        ink.isHidden = !hasInk || ink.colors == nil || line.isEmpty
        label?.alpha = ink.isHidden ? 1 : 0
        ink.frame = content.bounds
        inkMask.frame = ink.bounds
        inkMask.attributedText = NSAttributedString(string: line, attributes: ProfileHeaderView.nameAttributes(color: .white))
        CATransaction.commit()
    }
    func place(avatar: UIView, title: UIView, text: CGRect, width: CGFloat, alpha: CGFloat, hidden: Bool) {
        ring.isHidden = hidden || avatar.isHidden || ring.image == nil || avatar.bounds.width < 46
        ring.frame = KiteFrameLayout.avatar(avatar.frame,art["avatar"])
        ring.alpha = avatar.alpha
        ribbon.isHidden = hidden || title.isHidden || ribbon.image == nil || alpha < 0.05 || text.isEmpty
        ribbon.frame = KiteFrameLayout.ribbonRect(text, width: width, height: max(38, text.height + 13))
        ribbon.alpha = alpha
    }
    // KITE_GRADIENT
}

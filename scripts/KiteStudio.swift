
// The transparent aperture, in pixels of the 304 x 304 catalog art.
// Custom uploads are centered with an 80% aperture.
private enum KiteFrameLayout {
    static let holes: [[CGFloat]] = [[154,174,99],[156,174,103],[150,158,111],[152,154,105],[156,160,108],[152,158,99],[152,158,103],[152,160,121],[144,160,113],[150,134,109],[152,146,95],[142,134,104],[152,166,105],[150,158,113],[149,150,119],[152,156,123],[150,152,111],[146,154,127],[152,162,112],[164,150,111],[144,158,117],[154,154,117],[152,154,115],[144,146,111],[168,164,99],[152,154,103],[140,152,101],[154,158,121],[152,148,119],[144,152,121],[152,134,115],[152,152,119],[138,152,113],[152,152,115],[155,150,116],[138,150,121]]
    static func avatar(_ circle: CGRect, _ url: String?) -> CGRect {
        guard circle.width > 0 else { return .zero }
        let name = ((url ?? "") as NSString).lastPathComponent
        guard name.hasPrefix("avatar"), name.hasSuffix(".png"),
              let n = Int(name.dropFirst(6).dropLast(4)), n >= 1, n <= holes.count else {
            return circle.insetBy(dx: -circle.width / 8, dy: -circle.height / 8)
        }
        let v = holes[n - 1]
        let scale = circle.width / (2 * v[2])
        return CGRect(x: circle.midX - v[0] * scale, y: circle.midY - v[1] * scale,
                      width: 304 * scale, height: 304 * scale)
    }
    static func ribbon(_ image: UIImage) -> UIImage {
        guard let cg = image.cgImage else { return image }
        let scaled = UIImage(cgImage: cg, scale: CGFloat(cg.width) / 176, orientation: .up)
        let inset = min(9, scaled.size.height * 0.30)
        return scaled.resizableImage(withCapInsets: UIEdgeInsets(top: inset, left: 50, bottom: inset, right: 50), resizingMode: .stretch)
    }
    static func ribbonRect(_ text: CGRect, width: CGFloat, height: CGFloat) -> CGRect {
        let w = min(max(0,width - 8), max(122, text.width + 106))
        let left = max(4, min(width - w - 4, text.midX - w / 2))
        return CGRect(x: left, y: text.midY - height / 2, width: w, height: height)
    }
}

// Load catalog artwork from the app. Use the existing authenticated connection for
// uploaded frames and photos, with the public image endpoint as a fallback.
private enum KiteImages {
    static let cache = NSCache<NSString, UIImage>()
    static let base = "https://kitegrams.duckdns.org/studio/"
    static func load(_ url: String, context: AccountContext, done: @escaping (UIImage) -> Void) {
        guard url.hasPrefix(base), let link = URL(string: url) else { return }
        if let result = cache.object(forKey: url as NSString) { done(result); return }
        let finish: (UIImage) -> Void = { image in
            cache.setObject(image, forKey: url as NSString)
            done(image)
        }
        let path = String(url.dropFirst(base.count))
        if path.hasPrefix("art/"), link.pathExtension == "png",
           let file = Bundle.main.url(forResource: link.deletingPathExtension().lastPathComponent,
                                      withExtension: "png", subdirectory: "KiteStudio"),
           let image = UIImage(contentsOfFile: file.path) {
            finish(image)
            return
        }
        let fallback: () -> Void = {
            URLSession.shared.dataTask(with: link) { bytes, _, _ in
                guard let bytes, bytes.count <= 1500000, let image = UIImage(data: bytes) else { return }
                DispatchQueue.main.async { finish(image) }
            }.resume()
        }
        part(path, context: context, bytes: Data(), done: finish, failed: fallback)
    }

    private static func part(_ path: String, context: AccountContext, bytes: Data,
                             done: @escaping (UIImage) -> Void, failed: @escaping () -> Void) {
        let payload: [String:Any] = ["op":"asset", "path":path, "offset":bytes.count]
        guard let json = try? JSONSerialization.data(withJSONObject: payload),
              let params = String(data: json, encoding: .utf8) else { failed(); return }
        let signal = context.engine.messages.invokeBotCustomMethod(botId: context.account.peerId,
            method: "kite.profile.studio.v1", params: params)
        let _ = (signal |> deliverOnMainQueue).startStandalone(next: { value in
            guard let reply = (try? JSONSerialization.jsonObject(with: Data(value.utf8))) as? [String:Any],
                  let size = reply["size"] as? Int, size > 0, size <= 1500000,
                  let encoded = reply["bytes"] as? String, let data = Data(base64Encoded: encoded),
                  !data.isEmpty, data.count + bytes.count <= size else { failed(); return }
            var result = bytes
            result.append(data)
            if result.count == size, let image = UIImage(data: result) { done(image) }
            else if result.count < size && data.count == 300000 {
                part(path, context: context, bytes: result, done: done, failed: failed)
            } else { failed() }
        }, error: { _ in failed() })
    }
}

private final class KiteProfileStudio: NSObject {
    private var owner: Int64 = 0
    private var art = [String:String]()
    private var visible = false
    private var nick = ""
    var hasNameFrame: Bool { !(art["name"] ?? "").isEmpty }
    var relayout: (() -> Void)?
    private var latestAvatar: CGRect = .zero
    private var request: Disposable?
    private var generation = 0
    private var context: AccountContext?
    private let ring = UIImageView(), ribbon = UIImageView(), cover = UIImageView()
    private(set) var tags = [String]()
    private let button = UIButton(type: .system)
    private let ink = CAGradientLayer(), backdrop = CAGradientLayer()
    private let mask = UILabel()
    private weak var original: UIView?
    private var refresh: Foundation.Timer?
    var open: (() -> Void)?
    @objc private func launch() { self.open?() }
    deinit { refresh?.invalidate(); request?.dispose() }

    func place(id: Int64, context: AccountContext, host: UIView, background: UIView, title: UIView, original: UIView,
               text: String, frame: CGRect, avatar: CGRect, headerHeight: CGFloat, show: Bool, edit: Bool) {
        self.context = context
        if ring.superview == nil {
            for v: UIView in [ring,ribbon,button] { host.addSubview(v) }
            // Keep the band independent of the native 2000pt cover and its fade mask.
            host.insertSubview(cover, aboveSubview: background)
            cover.isUserInteractionEnabled = false
            mask.lineBreakMode = .byTruncatingTail
            ring.contentMode = .scaleAspectFit
            ribbon.contentMode = .scaleToFill
            cover.clipsToBounds = true
            cover.contentMode = .scaleAspectFill
            cover.alpha = 0.8
            cover.layer.addSublayer(backdrop)
            button.setTitle("Оформление", for: .normal)
            button.titleLabel?.font = .systemFont(ofSize: 13, weight: .semibold)
            button.addTarget(self, action: #selector(launch), for: .touchUpInside)
            button.backgroundColor = UIColor(white: 0.05, alpha: 0.68)
            button.clipsToBounds = true
            button.setTitleColor(.white, for: .normal)
            button.layer.cornerRadius = 16
            mask.font = .systemFont(ofSize: 28, weight: .medium)
            mask.textAlignment = .center
            mask.textColor = .white
            title.layer.addSublayer(ink)
            ink.mask = mask.layer
            self.original = original
        }
        let changed = owner != id
        if changed {
            owner = id
            apply([:])
            refresh?.invalidate()
            fetch()
            refresh = Foundation.Timer.scheduledTimer(withTimeInterval: 45, repeats: true) { [weak self] _ in
                guard let self, self.ring.window != nil else { return }
                self.fetch()
            }
        }
        visible = show && id > 0
        nick = text
        button.isHidden = !edit || !visible
        button.frame = CGRect(x: max(8, host.bounds.width-113), y: avatar.midY-16, width: 102, height: 32)
        latestAvatar = avatar
        ring.frame = KiteFrameLayout.avatar(avatar,art["avatar"])
        ribbon.frame = KiteFrameLayout.ribbonRect(frame,width: host.bounds.width,height: 42)
        for v: UIView in [ring, ribbon, button] { host.bringSubviewToFront(v) }
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        let visibleHeight = max(0, headerHeight + 3)
        cover.frame = CGRect(x: 0, y: 0, width: host.bounds.width, height: visibleHeight)
        backdrop.frame = cover.bounds
        ink.frame = CGRect(x: -frame.width/2, y: -frame.height/2, width: frame.width, height: frame.height)
        mask.frame = ink.bounds
        mask.text = nick
        updateVisibility()
        CATransaction.commit()
    }

    private func updateVisibility() {
        ring.isHidden = !visible || latestAvatar.width < 42 || ring.image == nil
        ribbon.isHidden = !visible || ribbon.image == nil
        cover.isHidden = !visible || (cover.image == nil && backdrop.colors == nil)
        backdrop.isHidden = !visible || cover.image != nil
        ink.isHidden = !visible || ink.colors == nil
        original?.alpha = ink.isHidden ? 1 : 0
    }

    private func gradient(_ layer: CAGradientLayer,_ value: String?) {
        layer.removeAnimation(forKey: "shine")
        layer.colors = nil
        let colors = (value ?? "").split(separator: ",").compactMap { part -> CGColor? in
            guard let c = UInt32(part.dropFirst(),radix:16) else { return nil }
            return UIColor(red:CGFloat(c>>16)/255,green:CGFloat((c>>8)&255)/255,blue:CGFloat(c&255)/255,alpha:1).cgColor
        }
        guard colors.count >= 2 else { return }
        layer.colors = colors
        layer.startPoint = CGPoint(x:0,y:0)
        layer.endPoint = CGPoint(x:1,y:0.6)
        if !UIAccessibility.isReduceMotionEnabled {
            let shine = CABasicAnimation(keyPath:"colors")
            shine.fromValue = colors
            shine.toValue = Array(colors.reversed())
            shine.duration = 3
            shine.autoreverses = true
            shine.repeatCount = .infinity
            layer.add(shine,forKey:"shine")
        }
    }

    func showSaved(_ style: [String:Any]) {
        generation += 1
        request?.dispose()
        apply(style)
    }
    private func apply(_ data: [String:Any]) {
        let previousName = hasNameFrame
        let previousTags = tags
        tags = data["tags"] as? [String] ?? []
        gradient(ink,data["gradient"] as? String)
        gradient(backdrop,data["background"] as? String)
        for (key,view) in [("avatar",ring),("name",ribbon),("banner",cover)] {
            let url = data[key] as? String ?? ""
            if art[key] == url && view.image != nil { continue }
            art[key] = url
            view.image = nil
            guard let context else { continue }
            KiteImages.load(url, context: context) { [weak self,weak view] image in
                guard let self, self.art[key] == url else { return }
                view?.image = key == "name" ? KiteFrameLayout.ribbon(image) : image
                self.updateVisibility()
            }
        }
        ring.frame = KiteFrameLayout.avatar(latestAvatar,art["avatar"])
        updateVisibility()
        if previousName != hasNameFrame || previousTags != tags {
            DispatchQueue.main.async { [weak self] in self?.relayout?() }
        }
    }

    func fetch() {
        let id = owner
        guard id > 0, let context else { return }
        generation += 1
        let version = generation
        request?.dispose()
        let signal = context.engine.messages.invokeBotCustomMethod(botId: context.account.peerId,
            method: "kite.profile.studio.v1", params: "{\"op\":\"profile\",\"peer\":\(id)}")
        request = (signal |> deliverOnMainQueue).start(next: { [weak self] value in
            guard let self, self.owner == id, self.generation == version else { return }
            if let data = (try? JSONSerialization.jsonObject(with: Data(value.utf8))) as? [String:Any], data["error"] == nil {
                self.apply(data)
            } else {
                self.fetchHTTP(version)
            }
        }, error: { [weak self] _ in
            if self?.generation == version { self?.fetchHTTP(version) }
        })
    }

    private func fetchHTTP(_ version: Int) {
        let id = owner
        guard id > 0, let url = URL(string:"https://kitegrams.duckdns.org/studio/profile/\(id)") else { return }
        URLSession.shared.dataTask(with:url) { [weak self] bytes,_,_ in
            guard let bytes, let data = (try? JSONSerialization.jsonObject(with:bytes)) as? [String:Any] else { return }
            DispatchQueue.main.async {
                if self?.owner == id && self?.generation == version { self?.apply(data) }
            }
        }.resume()
    }
}

// WALLET_MODULE
private final class KiteWalletStudio {
    let color = CAGradientLayer()
    private var uid: Int64 = 0
    private var last: TimeInterval = 0
    func bind(_ id: Int64, view: UIView) {
        if color.superlayer == nil {
            view.layer.insertSublayer(color, at: 0)
            color.opacity = 0.88
        }
        color.frame = view.bounds
        color.cornerRadius = view.bounds.width * 0.055
        if id == uid && Date().timeIntervalSince1970-last < 30 { return }
        if uid != id { color.colors = nil }
        uid = id
        last = Date().timeIntervalSince1970
        guard let url = URL(string:"https://kitegrams.duckdns.org/studio/profile/\(id)") else { return }
        URLSession.shared.dataTask(with:url) { [weak self] bytes,_,_ in
            guard let bytes, let data = (try? JSONSerialization.jsonObject(with:bytes)) as? [String:Any] else { return }
            DispatchQueue.main.async {
                guard let self, self.uid == id else { return }
                let colors = (data["wallet"] as? String ?? "").split(separator:",").compactMap { part -> CGColor? in
                    guard let c = UInt32(part.dropFirst(),radix:16) else { return nil }
                    return UIColor(red:CGFloat(c>>16)/255,green:CGFloat((c>>8)&255)/255,blue:CGFloat(c&255)/255,alpha:1).cgColor
                }
                self.color.colors = colors.count > 1 ? colors : nil
            }
        }.resume()
    }
}

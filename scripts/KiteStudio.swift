
private final class KiteProfileStudio: NSObject {
    private var owner: Int64 = 0
    private var art = [String:String]()
    private var visible = false
    private var nick = ""
    private let ring = UIImageView(), ribbon = UIImageView(), mark = UIImageView(), cover = UIImageView()
    private let tag = UILabel(), button = UIButton(type: .system)
    private let ink = CAGradientLayer(), backdrop = CAGradientLayer()
    private let mask = UILabel()
    private weak var original: UIView?
    private var refresh: Foundation.Timer?
    var open: (() -> Void)?
    @objc private func launch() { self.open?() }
    deinit { refresh?.invalidate() }

    func place(id: Int64, host: UIView, background: UIView, title: UIView, original: UIView,
               text: String, frame: CGRect, status: CGRect, avatar: CGRect, headerHeight: CGFloat, show: Bool, edit: Bool) {
        if ring.superview == nil {
            for v: UIView in [ring,ribbon,mark,tag,button] { host.addSubview(v) }
            background.addSubview(cover)
            cover.clipsToBounds = true
            cover.contentMode = .scaleAspectFill
            cover.alpha = 0.8
            background.layer.insertSublayer(backdrop, below: cover.layer)
            button.setTitle("Оформление", for: .normal)
            button.titleLabel?.font = .systemFont(ofSize: 13, weight: .semibold)
            button.addTarget(self, action: #selector(launch), for: .touchUpInside)
            for v: UIView in [button, tag] {
                v.backgroundColor = UIColor(white: 0.05, alpha: 0.68)
                v.clipsToBounds = true
            }
            button.setTitleColor(.white, for: .normal)
            button.layer.cornerRadius = 16
            tag.textColor = .white
            tag.textAlignment = .center
            tag.font = .systemFont(ofSize: 11, weight: .bold)
            tag.adjustsFontSizeToFitWidth = true
            tag.layer.cornerRadius = 9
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
        ring.frame = avatar.insetBy(dx: -avatar.width*0.125, dy: -avatar.height*0.125)
        ribbon.frame = frame.insetBy(dx: -34, dy: -5)
        mark.frame = CGRect(x: max(4,frame.minX-27), y: frame.midY-10,width: 20,height: 20)
        let left = max(status.maxX+6,frame.midX+6)
        tag.frame = CGRect(x:left,y:status.midY-9,width:max(0,min(160,host.bounds.width-left-9)),height:18)
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        let visibleHeight = max(0, headerHeight + 3)
        cover.frame = CGRect(x: 0, y: background.bounds.maxY - visibleHeight, width: background.bounds.width, height: visibleHeight)
        backdrop.frame = cover.frame
        ink.frame = CGRect(x: -frame.width/2, y: -frame.height/2, width: frame.width, height: frame.height)
        mask.frame = ink.bounds
        mask.text = nick
        updateVisibility()
        CATransaction.commit()
    }

    private func updateVisibility() {
        for v: UIView in [ring,ribbon,mark,cover] { v.isHidden = !visible }
        tag.isHidden = !visible || (tag.text ?? "").isEmpty || tag.bounds.width < 42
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

    private func apply(_ data: [String:Any]) {
        tag.text = data["tag"] as? String
        gradient(ink,data["gradient"] as? String)
        gradient(backdrop,data["background"] as? String)
        for (key,view) in [("avatar",ring),("name",ribbon),("badge",mark),("banner",cover)] {
            let url = data[key] as? String ?? ""
            if art[key] == url && view.image != nil { continue }
            art[key] = url
            view.image = nil
            guard url.hasPrefix("https://kitegrams.duckdns.org/studio/"), let link = URL(string:url) else { continue }
            URLSession.shared.dataTask(with: link) { [weak self,weak view] bytes,_,_ in
                guard let bytes, bytes.count < 1500000, let image = UIImage(data: bytes) else { return }
                DispatchQueue.main.async {
                    guard let self, self.art[key] == url else { return }
                    view?.image = image
                    self.updateVisibility()
                }
            }.resume()
        }
        updateVisibility()
    }

    func fetch() {
        let id = owner
        guard id > 0, let url = URL(string:"https://kitegrams.duckdns.org/studio/profile/\(id)") else { return }
        URLSession.shared.dataTask(with:url) { [weak self] bytes,_,_ in
            guard let bytes, let data = (try? JSONSerialization.jsonObject(with:bytes)) as? [String:Any] else { return }
            DispatchQueue.main.async {
                if self?.owner == id { self?.apply(data) }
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

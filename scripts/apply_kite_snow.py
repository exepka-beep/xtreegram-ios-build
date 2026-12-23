#!/usr/bin/env python3
"""Add KiteGrams's falling snowflakes plus a Settings screen to Telegram-iOS.

The overlay is a transparent borderless UIWindow at a high windowLevel, so it
sits above Telegram's Display/Metal content instead of below it. It seeds
flakes across the *whole* screen (not an emitter point in a corner), follows
the active windowScene and rotation, and never intercepts touches.

The Settings row lives in PeerInfoSettingsItems.swift -- the same module that
builds Settings -- because Swift cannot see internal types across Bazel modules.
Both files are already compiled, so no BUILD changes are needed.
"""

import pathlib
import sys

ROOT = pathlib.Path(sys.argv[1])
APP_DELEGATE = ROOT / "submodules/TelegramUI/Sources/AppDelegate.swift"
SETTINGS_ITEMS = ROOT / "submodules/TelegramUI/Components/PeerInfo/PeerInfoScreen/Sources/PeerInfoSettingsItems.swift"

MARKER = "KiteGrams: snowfall overlay"

INSTALL_ANCHOR = "        self.window?.makeKeyAndVisible()\n"
INSTALL_NEW = """        self.window?.makeKeyAndVisible()
        KiteSnowfall.shared.install(in: self.window)
"""

ROW_ANCHOR = '''    items[.shortcuts]!.append(PeerInfoScreenDisclosureItem(id: 1, text: presentationData.strings.Settings_SavedMessages, icon: PresentationResourcesSettings.savedMessages, action: {
        interaction.openSettings(.savedMessages)
    }))
'''
ROW_NEW = ROW_ANCHOR + '''    items[.shortcuts]!.append(PeerInfoScreenDisclosureItem(id: 9001, text: "❄️ Снежинки", icon: PresentationResourcesSettings.appearance, action: {
        context.sharedContext.mainWindow?.present(KiteSnowfallSettingsController(navigationBarPresentationData: nil), on: .root)
    }))
'''

# AppDelegate.swift (TelegramUI module): overlay + singleton.
OVERLAY_SOURCE = '''
// KiteGrams: snowfall overlay, drawn inside the application window.
private final class KiteSnowfallView: UIView {
    private struct Flake {
        var x: CGFloat
        var y: CGFloat
        var radius: CGFloat
        var speed: CGFloat
        var drift: CGFloat
        var phase: CGFloat
        var alpha: CGFloat
    }

    private var flakes: [Flake] = []
    private var displayLink: CADisplayLink?
    private var lastTimestamp: CFTimeInterval = 0
    private var sizeScale: CGFloat = 1.0
    private var speedScale: CGFloat = 1.0
    private var targetCount: Int = 80
    private var wind: CGFloat = 0

    override init(frame: CGRect) {
        super.init(frame: frame)
        self.isUserInteractionEnabled = false
        self.isOpaque = false
        self.backgroundColor = .clear
        self.autoresizingMask = [.flexibleWidth, .flexibleHeight]
        self.reload()
        NotificationCenter.default.addObserver(self, selector: #selector(self.reload), name: NSNotification.Name("KiteSnowfallChanged"), object: nil)
        let link = CADisplayLink(target: self, selector: #selector(self.tick(_:)))
        link.add(to: .main, forMode: .common)
        self.displayLink = link
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    deinit {
        self.displayLink?.invalidate()
        NotificationCenter.default.removeObserver(self)
    }

    @objc private func reload() {
        let defaults = UserDefaults.standard
        let enabled = defaults.object(forKey: "kite_snow_enabled") as? Bool ?? true
        let size = defaults.object(forKey: "kite_snow_size") as? Double ?? 0.45
        let speed = defaults.object(forKey: "kite_snow_speed") as? Double ?? 0.35
        let density = defaults.object(forKey: "kite_snow_density") as? Double ?? 0.50
        let windValue = defaults.object(forKey: "kite_snow_wind") as? Double ?? 0.30
        self.sizeScale = 0.6 + CGFloat(size) * 1.4
        self.speedScale = 0.5 + CGFloat(speed) * 1.5
        self.wind = (CGFloat(windValue) - 0.5) * 70.0
        self.targetCount = enabled ? Int(24 + density * 196) : 0
        if self.flakes.count > self.targetCount {
            self.flakes.removeLast(self.flakes.count - self.targetCount)
        }
        while self.flakes.count < self.targetCount {
            let radius = (1.2 + CGFloat.random(in: 0 ... 2.2)) * self.sizeScale
            self.flakes.append(Flake(
                x: CGFloat.random(in: 0 ... max(1, self.bounds.width)),
                y: CGFloat.random(in: -self.bounds.height ... 0),
                radius: radius,
                speed: (28 + CGFloat.random(in: 0 ... 70)) * self.speedScale,
                drift: 0.6 + CGFloat.random(in: 0 ... 0.8),
                phase: CGFloat.random(in: 0 ... 6.28),
                alpha: 0.35 + CGFloat.random(in: 0 ... 0.45)
            ))
        }
        self.isHidden = !enabled
        self.setNeedsDisplay()
    }

    @objc private func tick(_ link: CADisplayLink) {
        if self.isHidden { return }
        if self.lastTimestamp == 0 {
            self.lastTimestamp = link.timestamp
            return
        }
        var dt = CGFloat(link.timestamp - self.lastTimestamp)
        self.lastTimestamp = link.timestamp
        if dt > 0.1 { dt = 1.0 / 60.0 }
        let w = self.bounds.width
        let h = self.bounds.height
        for i in self.flakes.indices {
            self.flakes[i].phase += dt * 1.4
            self.flakes[i].y += self.flakes[i].speed * dt
            self.flakes[i].x += (self.wind * self.flakes[i].drift + sin(self.flakes[i].phase) * 8) * dt
            if self.flakes[i].y - self.flakes[i].radius > h {
                self.flakes[i].y = -self.flakes[i].radius * 2
                self.flakes[i].x = CGFloat.random(in: 0 ... max(1, w))
            }
            if self.flakes[i].x < -20 { self.flakes[i].x = w + 20 }
            if self.flakes[i].x > w + 20 { self.flakes[i].x = -20 }
        }
        self.setNeedsDisplay()
    }

    private var lastLayoutSize: CGSize = .zero

    override func layoutSubviews() {
        super.layoutSubviews()
        // The window can still be zero-sized when the overlay is installed, so
        // all flakes would be seeded at (0, 0). Re-seed across the full screen
        // as soon as real bounds arrive (or the device rotates).
        let size = self.bounds.size
        guard size.width > 0, size.height > 0 else { return }
        if size.width != self.lastLayoutSize.width || size.height != self.lastLayoutSize.height {
            self.lastLayoutSize = size
            self.flakes.removeAll()
            self.reload()
        }
    }

    override func draw(_ rect: CGRect) {
        guard let context = UIGraphicsGetCurrentContext() else { return }
        context.clear(rect)
        let color: UIColor
        if #available(iOS 13.0, *) {
            color = self.traitCollection.userInterfaceStyle == .dark
                ? UIColor.white
                : UIColor(red: 0.56, green: 0.72, blue: 0.87, alpha: 1.0)
        } else {
            color = UIColor(red: 0.56, green: 0.72, blue: 0.87, alpha: 1.0)
        }
        context.setFillColor(color.cgColor)
        for flake in self.flakes {
            context.setAlpha(flake.alpha)
            context.fillEllipse(in: CGRect(x: flake.x - flake.radius, y: flake.y - flake.radius,
                                           width: flake.radius * 2, height: flake.radius * 2))
        }
    }
}

private final class KiteSnowfallWindow: UIWindow {
    // The snowflake overlay must never intercept touches meant for the app.
    override func hitTest(_ point: CGPoint, with event: UIEvent?) -> UIView? {
        return nil
    }
}

final class KiteSnowfall: NSObject {
    static let shared = KiteSnowfall()
    private var overlayWindow: KiteSnowfallWindow?
    private var overlayView: KiteSnowfallView?

    func install(in window: UIWindow?) {
        guard self.overlayWindow == nil else { return }
        let scene = window?.windowScene
        let overlay = KiteSnowfallWindow(frame: window?.bounds ?? UIScreen.main.bounds)
        overlay.windowScene = scene
        overlay.windowLevel = UIWindow.Level.alert + 1
        overlay.backgroundColor = .clear
        overlay.isOpaque = false
        overlay.isUserInteractionEnabled = false
        let view = KiteSnowfallView(frame: overlay.bounds)
        view.autoresizingMask = [.flexibleWidth, .flexibleHeight]
        overlay.rootViewController = {
            let controller = UIViewController()
            controller.view.backgroundColor = .clear
            controller.view.isUserInteractionEnabled = false
            controller.view.addSubview(view)
            return controller
        }()
        overlay.isHidden = false
        self.overlayWindow = overlay
        self.overlayView = view
    }
}
'''

# PeerInfoSettingsItems.swift (PeerInfoScreen module): the Settings screen.
SETTINGS_SOURCE = '''
// KiteGrams: snowfall settings controller. Defined in this module so the
// Settings row can construct it (Swift cannot see internal types across modules).
final class KiteSnowfallSettingsController: ViewController {
    private let stack = UIStackView()

    override init(navigationBarPresentationData: NavigationBarPresentationData?) {
        super.init(navigationBarPresentationData: navigationBarPresentationData)
        self.title = "Снежинки"
        self.navigationItem.title = "Снежинки"
    }

    required init(coder aDecoder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    override func displayNodeDidLoad() {
        super.displayNodeDidLoad()
        self.stack.axis = .vertical
        self.stack.spacing = 18
        self.stack.translatesAutoresizingMaskIntoConstraints = false
        self.displayNode.view.addSubview(self.stack)
        NSLayoutConstraint.activate([
            self.stack.leadingAnchor.constraint(equalTo: self.displayNode.view.leadingAnchor, constant: 20),
            self.stack.trailingAnchor.constraint(equalTo: self.displayNode.view.trailingAnchor, constant: -20),
            self.stack.topAnchor.constraint(equalTo: self.displayNode.view.topAnchor, constant: 76)
        ])

        self.stack.addArrangedSubview(self.makeSwitchRow(title: "Включить снежинки", key: "kite_snow_enabled", initial: true) { value in
            UserDefaults.standard.set(value, forKey: "kite_snow_enabled")
        })
        self.stack.addArrangedSubview(self.makeSliderRow(title: "Размер", key: "kite_snow_size", initial: 0.45))
        self.stack.addArrangedSubview(self.makeSliderRow(title: "Скорость", key: "kite_snow_speed", initial: 0.35))
        self.stack.addArrangedSubview(self.makeSliderRow(title: "Количество", key: "kite_snow_density", initial: 0.50))
        self.stack.addArrangedSubview(self.makeSliderRow(title: "Ветер", key: "kite_snow_wind", initial: 0.30))

        let hint = UILabel()
        hint.text = "Снег рисуется только внутри приложения и не перехватывает нажатия."
        hint.numberOfLines = 0
        hint.font = .systemFont(ofSize: 13)
        hint.textColor = .secondaryLabel
        self.stack.addArrangedSubview(hint)

        let done = UIButton(type: .system)
        done.setTitle("Готово", for: .normal)
        done.addTarget(self, action: #selector(self.close), for: .touchUpInside)
        self.stack.addArrangedSubview(done)
    }

    private func makeSwitchRow(title: String, key: String, initial: Bool, _ changed: @escaping (Bool) -> Void) -> UIView {
        let row = UIView()
        row.backgroundColor = .secondarySystemBackground
        row.layer.cornerRadius = 10
        let label = UILabel()
        label.text = title
        label.translatesAutoresizingMaskIntoConstraints = false
        row.addSubview(label)
        let control = UISwitch()
        control.isOn = UserDefaults.standard.object(forKey: key) as? Bool ?? initial
        control.translatesAutoresizingMaskIntoConstraints = false
        control.addValueChangedTarget { source in
            guard let toggle = source as? UISwitch else { return }
            changed(toggle.isOn)
            NotificationCenter.default.post(name: NSNotification.Name("KiteSnowfallChanged"), object: nil)
        }
        row.addSubview(control)
        NSLayoutConstraint.activate([
            label.leadingAnchor.constraint(equalTo: row.leadingAnchor, constant: 14),
            label.centerYAnchor.constraint(equalTo: row.centerYAnchor),
            control.trailingAnchor.constraint(equalTo: row.trailingAnchor, constant: -14),
            control.centerYAnchor.constraint(equalTo: row.centerYAnchor),
            row.heightAnchor.constraint(equalToConstant: 50)
        ])
        return row
    }

    private func makeSliderRow(title: String, key: String, initial: Double) -> UIView {
        let row = UIView()
        row.backgroundColor = .secondarySystemBackground
        row.layer.cornerRadius = 10
        let label = UILabel()
        label.text = title
        label.translatesAutoresizingMaskIntoConstraints = false
        row.addSubview(label)
        let slider = UISlider()
        slider.value = Float(UserDefaults.standard.object(forKey: key) as? Double ?? initial)
        slider.translatesAutoresizingMaskIntoConstraints = false
        slider.addValueChangedTarget { source in
            guard let slider = source as? UISlider else { return }
            UserDefaults.standard.set(Double(slider.value), forKey: key)
            NotificationCenter.default.post(name: NSNotification.Name("KiteSnowfallChanged"), object: nil)
        }
        row.addSubview(slider)
        NSLayoutConstraint.activate([
            label.topAnchor.constraint(equalTo: row.topAnchor, constant: 8),
            label.leadingAnchor.constraint(equalTo: row.leadingAnchor, constant: 14),
            slider.topAnchor.constraint(equalTo: label.bottomAnchor, constant: 4),
            slider.leadingAnchor.constraint(equalTo: row.leadingAnchor, constant: 14),
            slider.trailingAnchor.constraint(equalTo: row.trailingAnchor, constant: -14),
            slider.bottomAnchor.constraint(equalTo: row.bottomAnchor, constant: -10)
        ])
        return row
    }

    @objc private func close() {
        self.presentingViewController?.dismiss(animated: true, completion: nil)
    }
}

private final class KiteControlTarget: NSObject {
    private let action: (UIControl) -> Void
    init(action: @escaping (UIControl) -> Void) {
        self.action = action
        super.init()
    }
    @objc func handle(_ sender: UIControl) {
        self.action(sender)
    }
}

private var kiteControlTargets: [NSObject: KiteControlTarget] = [:]

private extension UIControl {
    func addValueChangedTarget(_ action: @escaping (UIControl) -> Void) {
        let target = KiteControlTarget(action: action)
        kiteControlTargets[self] = target
        self.addTarget(target, action: #selector(KiteControlTarget.handle(_:)), for: .valueChanged)
    }
}
'''


def replace_once(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one match, found {count}")
    return text.replace(old, new, 1)


def main() -> None:
    app = APP_DELEGATE.read_text(encoding="utf-8")
    if MARKER in app:
        print("kitegrams snow: already patched")
        return
    app = replace_once(app, INSTALL_ANCHOR, INSTALL_NEW, "AppDelegate.snow install")
    class_decl = "@objc(AppDelegate) class AppDelegate: UIResponder, UIApplicationDelegate"
    app = replace_once(app, class_decl, OVERLAY_SOURCE + "\n" + class_decl, "AppDelegate.snow class")
    APP_DELEGATE.write_text(app, encoding="utf-8")
    print("kitegrams snow: full-screen overlay installed on application window")

    settings = SETTINGS_ITEMS.read_text(encoding="utf-8")
    settings = replace_once(settings, ROW_ANCHOR, ROW_NEW, "PeerInfoSettingsItems.snow row")
    settings = settings + "\n" + SETTINGS_SOURCE
    SETTINGS_ITEMS.write_text(settings, encoding="utf-8")
    print("kitegrams snow: Settings row + controller added")


if __name__ == "__main__":
    main()

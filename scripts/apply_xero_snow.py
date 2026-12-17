#!/usr/bin/env python3
"""Add XeroGram's falling snowflakes to the iOS window.

A tiny CAEmitterLayer is installed on the app window after it becomes visible.
It is view-based rather than a bare layer so its emitter line follows rotation.
The snowflake texture is an embedded 16x16 PNG: no bundle asset, no ImageIO
probe at startup (the same path that produced the white-screen crash in older
sideload builds).
"""

import pathlib
import sys

ROOT = pathlib.Path(sys.argv[1])
TARGET = ROOT / "submodules/TelegramUI/Sources/AppDelegate.swift"

SNOW_PNG_BASE64 = (
    "iVBORw0KGgoAAAANSUhEUgAAABAAAAAQCAYAAAAf8/9hAAAAx0lEQVR42q2TIQ6EMBREm1QgEAgsBoupWY2v4QA4FA7HEbAcAs8JuAIH2VuwQ/KabFjUFvHMMDMtv605jsPcYEUqMkjRfrx3wVyUohIOKrT8WvQdTkRBoBZeNODRHJ7kWmD58MLcil4M0KN5PEXYSSjIaT8NnRjFJGaY0Do8jowJq5dsscV4hhaxwoI24qnJWMOEK5p7VjsDm9hhQ5vweDKp4ZgcwxpYaSX4hh1txtOQyR4piP6F6CFGH+MjFyn6Kj/ymP56zh9liD+iDzksugAAAABJRU5ErkJggg=="
)

CLASS_DECL = "@objc(AppDelegate) class AppDelegate: UIResponder, UIApplicationDelegate"

SNOW_CODE = """private final class XeroSnowfallView: UIView {
    override class var layerClass: AnyClass {
        return CAEmitterLayer.self
    }

    private var emitter: CAEmitterLayer {
        return self.layer as! CAEmitterLayer
    }

    override init(frame: CGRect) {
        super.init(frame: frame)
        self.isUserInteractionEnabled = false
        self.backgroundColor = .clear
        self.configure()
    }

    required init?(coder: NSCoder) {
        super.init(coder: coder)
        self.isUserInteractionEnabled = false
        self.backgroundColor = .clear
        self.configure()
    }

    private func configure() {
        guard let data = Data(base64Encoded: "%s"),
              let texture = UIImage(data: data)?.cgImage else {
            return
        }
        let cell = CAEmitterCell()
        cell.name = "xero-snowflake"
        cell.contents = texture
        cell.birthRate = 18
        cell.lifetime = 14
        cell.lifetimeRange = 3
        cell.velocity = 45
        cell.velocityRange = 22
        cell.yAcceleration = 7
        cell.emissionLongitude = .pi / 2
        cell.emissionRange = 0.45
        cell.scale = 0.45
        cell.scaleRange = 0.35
        cell.alphaRange = 0.35
        cell.alphaSpeed = -0.045
        cell.spin = 1.2
        cell.spinRange = 2.4

        let emitter = self.emitter
        emitter.name = "xero-snowfall"
        emitter.renderMode = .additive
        emitter.emitterShape = .line
        emitter.emitterCells = [cell]
        self.layoutSnowfall()
    }

    override func layoutSubviews() {
        super.layoutSubviews()
        self.layoutSnowfall()
    }

    private func layoutSnowfall() {
        self.emitter.frame = self.bounds
        self.emitter.emitterPosition = CGPoint(x: self.bounds.midX, y: -20)
        self.emitter.emitterSize = CGSize(width: self.bounds.width, height: 1)
    }
}

private func xeroInstallSnowfall(on window: UIWindow) {
    guard !window.subviews.contains(where: { $0 is XeroSnowfallView }) else {
        return
    }
    let snow = XeroSnowfallView(frame: window.bounds)
    snow.autoresizingMask = [.flexibleWidth, .flexibleHeight]
    window.addSubview(snow)
}

""" % SNOW_PNG_BASE64

ANCHOR = "        self.window?.makeKeyAndVisible()\n"
INSTALL = (
    ANCHOR
    + "        if let window = self.window {\n"
    + "            xeroInstallSnowfall(on: window)\n"
    + "        }\n"
)


def replace_once(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one match, found {count}")
    return text.replace(old, new, 1)


def main() -> None:
    text = TARGET.read_text(encoding="utf-8")
    text = replace_once(text, CLASS_DECL, SNOW_CODE + CLASS_DECL, "AppDelegate.snow class")
    text = replace_once(text, ANCHOR, INSTALL, "AppDelegate.snow install")
    TARGET.write_text(text, encoding="utf-8")
    print("xerogram snow: CAEmitterLayer installed on the main window")


if __name__ == "__main__":
    main()

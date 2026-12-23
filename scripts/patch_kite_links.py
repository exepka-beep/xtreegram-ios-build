from pathlib import Path
import sys


root = Path(sys.argv[1])


def patch(path, old, new, count=1):
    source = path.read_text(encoding="utf-8")
    if source.count(old) != count:
        raise RuntimeError(f"Unexpected source in {path}: {old.strip()}")
    path.write_text(source.replace(old, new), encoding="utf-8")


handling = root / "submodules/UrlHandling/Sources/UrlHandling.swift"
patch(handling, "public func isTelegramWebShortLink(_ url: String) -> Bool {", r'''private let kitePeerPath = try! NSRegularExpression(pattern: "^/(?:nft/[a-zA-Z0-9_-]+|(?:joinchat|joinchannel)/[a-zA-Z0-9_-]+|\\+[a-zA-Z0-9_-]+|c/[0-9]+(?:/[0-9]+){1,2}|(?!(?:nft|joinchat|joinchannel|c|s)(?:/|$))[a-zA-Z0-9_]{1,32}(?:/[0-9]+){0,2})/?$")
private let kiteWebPaths: Set<String> = ["admin", "api", "app", "assets", "bot", "bots", "debug", "docs", "download", "fragment", "healthz", "login", "metrics", "oauth", "privacy", "serverless", "shop", "static", "terms", "wallet", "web"]
private let kiteAppRoutes: Set<String> = ["resolve", "user", "join", "nft", "privatepost", "openmessage", "contact"]

public func kiteGramsWebLink(_ url: String) -> URL? {
    let absolute = url.contains("://") ? url : "https://\(url)"
    guard var components = URLComponents(string: absolute),
          let scheme = components.scheme?.lowercased(), scheme == "http" || scheme == "https",
          components.host?.lowercased() == "kitegrams.duckdns.org",
          components.user == nil, components.password == nil, components.port == nil else {
        return nil
    }
    let path = components.path
    let preview = path.hasPrefix("/s/")
    let route = preview ? String(path.dropFirst(2)) : path
    guard kitePeerPath.firstMatch(in: route, range: NSRange(route.startIndex..., in: route)) != nil,
          let first = route.split(separator: "/").first,
          !kiteWebPaths.contains(first.lowercased()),
          !components.percentEncodedPath.lowercased().contains("%2f") else {
        return nil
    }
    if preview {
        guard components.percentEncodedPath.hasPrefix("/s/") else { return nil }
        components.percentEncodedPath = String(components.percentEncodedPath.dropFirst(2))
    }
    if components.percentEncodedPath.hasSuffix("/") {
        components.percentEncodedPath = String(components.percentEncodedPath.dropLast())
    }
    components.scheme = "https"
    components.host = "t.me"
    return components.url
}

public func kiteGramsAppLink(_ url: URL) -> URL? {
    guard var components = URLComponents(url: url, resolvingAgainstBaseURL: false),
          let scheme = components.scheme?.lowercased(), scheme == "kitegrams" || scheme == "kitegrams-compat",
          let host = components.host, kiteAppRoutes.contains(host),
          components.user == nil, components.password == nil, components.port == nil,
          components.path.isEmpty || components.path == "/" else {
        return nil
    }
    components.scheme = "tg"
    return components.url
}

public func isTelegramWebShortLink(_ url: String) -> Bool {''')
patch(handling, """public func isTelegramMeLink(_ url: String) -> Bool {
    let schemes""", """public func isTelegramMeLink(_ url: String) -> Bool {
    if kiteGramsWebLink(url) != nil { return true }
    let schemes""")
patch(handling, """            var url = url
            if !url.contains("://")""", """            let originalUrl = url
            let kiteLink = kiteGramsWebLink(url)
            var url = kiteLink?.absoluteString ?? url
            if !url.contains("://")""")
patch(handling, """                                        return .result(.externalUrl(url))
                                    }
                                }
                            }
                        } else {
                            return .single(.result(.externalUrl(url)))""",
      """                                        return .result(.externalUrl(kiteLink != nil ? originalUrl : url))
                                    }
                                }
                            }
                        } else {
                            return .single(.result(.externalUrl(kiteLink != nil ? originalUrl : url)))""")

opening = root / "submodules/TelegramUI/Sources/OpenUrl.swift"
patch(opening, "if let host = parsedUrl.host, telegramMeHosts.contains(host) {",
      "if kiteGramsWebLink(parsedUrl.absoluteString) != nil || telegramMeHosts.contains(parsedUrl.host?.lowercased() ?? \"\") {",
      count=2)
patch(opening, "    var parsedUrl = canonicalUrl", "    var parsedUrl = kiteGramsAppLink(canonicalUrl) ?? canonicalUrl")

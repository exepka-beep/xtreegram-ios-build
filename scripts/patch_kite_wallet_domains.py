from pathlib import Path
import sys

root = Path(sys.argv[1])


def patch(path, edits):
    source = path.read_text(encoding="utf-8")
    for old, new, count in edits:
        if source.count(old) != count:
            raise RuntimeError(f"Unexpected source in {path}: {old.strip()}")
        source = source.replace(old, new)
    path.write_text(source, encoding="utf-8")


patch(root / "submodules/TelegramCore/Sources/TelegramEngine/Payments/StarGifts.swift", [
    ("            case ownerName\n", "            case ownerName\n            case walletOwnerName\n", 1),
    ("        public let owner: Owner?\n", "        public let owner: Owner?\n        public let walletOwnerName: String?\n", 1),
    ("resaleFeeBasisPoints: Int32? = nil) {",
     "resaleFeeBasisPoints: Int32? = nil, walletOwnerName: String? = nil) {", 1),
    ("            self.owner = owner\n", "            self.owner = owner\n            self.walletOwnerName = walletOwnerName\n", 1),
    ("            self.attributes = try container.decode([UniqueGift.Attribute].self, forKey: .attributes)",
     """            self.walletOwnerName = try container.decodeIfPresent(String.self, forKey: .walletOwnerName)
            self.attributes = try container.decode([UniqueGift.Attribute].self, forKey: .attributes)""", 1),
    ("            self.attributes = (try? decoder.decodeObjectArrayWithCustomDecoderForKey(CodingKeys.attributes.rawValue, decoder: { UniqueGift.Attribute(decoder: $0) })) ?? []",
     """            self.walletOwnerName = decoder.decodeOptionalStringForKey(CodingKeys.walletOwnerName.rawValue)
            self.attributes = (try? decoder.decodeObjectArrayWithCustomDecoderForKey(CodingKeys.attributes.rawValue, decoder: { UniqueGift.Attribute(decoder: $0) })) ?? []""", 1),
    ("            try container.encode(self.attributes, forKey: .attributes)",
     """            try container.encodeIfPresent(self.walletOwnerName, forKey: .walletOwnerName)
            try container.encode(self.attributes, forKey: .attributes)""", 1),
    ("            encoder.encodeObjectArray(self.attributes, forKey: CodingKeys.attributes.rawValue)",
     """            if let walletOwnerName = self.walletOwnerName {
                encoder.encodeString(walletOwnerName, forKey: CodingKeys.walletOwnerName.rawValue)
            }
            encoder.encodeObjectArray(self.attributes, forKey: CodingKeys.attributes.rawValue)""", 1),
    ("                resaleFeeBasisPoints: self.resaleFeeBasisPoints\n",
     "                resaleFeeBasisPoints: self.resaleFeeBasisPoints,\n                walletOwnerName: self.walletOwnerName\n", 4),
    ("                resaleFeeBasisPoints: starGiftUniqueData.feeBps\n",
     """                resaleFeeBasisPoints: starGiftUniqueData.feeBps,
                walletOwnerName: ownerAddress != nil && ownerName?.hasSuffix(".kite") == true ? ownerName : nil
""", 1),
])

patch(root / "submodules/TelegramUI/Components/Gifts/GiftViewScreen/Sources/GiftViewScreen.swift", [
    ("NSAttributedString(string: address, font: tableLargeMonospaceFont, textColor: tableLinkColor)",
     "NSAttributedString(string: uniqueGift.walletOwnerName ?? address, font: tableLargeMonospaceFont, textColor: tableLinkColor)", 1),
])

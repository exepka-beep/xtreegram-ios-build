import argparse
import copy
import hashlib
import shutil
import zipfile


def archive_hashes(archive):
    hashes = {}
    for item in archive.infolist():
        if item.filename in hashes:
            raise ValueError(f"Duplicate IPA entry: {item.filename}")
        with archive.open(item) as stream:
            hashes[item.filename] = hashlib.file_digest(stream, "sha256").digest()
    return hashes


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source")
    parser.add_argument("output")
    args = parser.parse_args()
    with zipfile.ZipFile(args.source) as source:
        expected = archive_hashes(source)
        if not any(name.endswith(".app/Info.plist") for name in expected):
            raise ValueError("IPA is missing its app bundle")
        with zipfile.ZipFile(args.output, "x", compression=zipfile.ZIP_STORED) as output:
            for item in source.infolist():
                entry = copy.copy(item)
                entry.compress_type = zipfile.ZIP_STORED
                with source.open(item) as original, output.open(entry, "w") as stored:
                    shutil.copyfileobj(original, stored, length=1024 * 1024)

    with zipfile.ZipFile(args.output) as output:
        if archive_hashes(output) != expected:
            raise ValueError("Repacking altered an IPA entry")
        if any(item.compress_type != zipfile.ZIP_STORED for item in output.infolist()):
            raise ValueError("The repacked IPA still contains compressed entries")
    print(f"Verified {len(expected)} unchanged IPA entries")


if __name__ == "__main__":
    main()

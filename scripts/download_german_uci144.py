"""Download the official UCI Statlog (German Credit Data, ID 144) archive and record its checksum."""
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZipFile
import json

URL = "https://archive.ics.uci.edu/static/public/144/statlog+german+credit+data.zip"
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "raw" / "german_uci144"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    archive = OUT / "statlog_german_credit_uci144.zip"
    if not archive.exists():
        with urlopen(URL, timeout=60) as response:
            archive.write_bytes(response.read())
    with ZipFile(archive) as bundle:
        names = bundle.namelist()
        if "german.data" not in names:
            raise ValueError(f"Expected german.data in archive, found {names}")
        for member in names:
            target = OUT / Path(member).name
            if not target.exists():
                target.write_bytes(bundle.read(member))
    data_file = OUT / "german.data"
    manifest = {
        "dataset_id": "german_uci144",
        "source_url": URL,
        "dataset_page": "https://archive.ics.uci.edu/dataset/144/statlog+german+credit+data",
        "retrieved_utc": datetime.now(timezone.utc).isoformat(),
        "archive_sha256": sha256(archive.read_bytes()).hexdigest(),
        "source_file": data_file.name,
        "source_sha256": sha256(data_file.read_bytes()).hexdigest(),
        "extracted_files": sorted(Path(n).name for n in names),
    }
    (OUT / "german_uci144_source_manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from urllib.request import urlopen

from pydantic import BaseModel

ROOT = Path(__file__).resolve().parents[2]
DOCUMENTS = ROOT / "data/documents"


class Scheme(BaseModel):
    scheme_id: str
    official_name: str
    ministry: str = "Ministry of Tribal Affairs"
    portal_url: str = "https://tribal.nic.in/"
    version: str
    source_filename: str
    source_url: str
    sha256: str | None = None


SCHEMES = [
    Scheme(scheme_id="pre", version="2022-10-17",
           official_name="Pre-Matric Scholarship for Scheduled Tribe Students Studying in Classes IX & X",
           source_filename="pre.pdf",
           source_url="https://tribal.nic.in/downloads/guidelines/pre-matric/guidelines-Pre-matric-17-Oct-2022.pdf"),
    Scheme(scheme_id="post", version="2023-03-15",
           official_name="Post Matric Scholarship for the Students Belonging to Scheduled Tribe for Studies in India",
           source_filename="post.pdf",
           source_url="https://tribal.nic.in/downloads/guidelines/post-matric/Post-matric-guidelines-15032023.pdf"),
    Scheme(scheme_id="nos", version="2022-10-07",
           official_name="National Overseas Scholarship for ST Students",
           source_filename="nos.pdf",
           source_url="https://tribal.nic.in/downloads/guidelines/NOS/RevisedGuidelinesNOS07102022.pdf"),
    Scheme(scheme_id="nfs", version="2022",
           official_name="National Fellowship & Scholarship for Higher Education of Scheduled Tribe Students",
           source_filename="nfs.pdf",
           source_url="https://tribal.nic.in/downloads/guidelines/NFS/GuidelinesFellowshipandScholarship2022.pdf"),
]


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def download(scheme: Scheme) -> None:
    path = DOCUMENTS / scheme.source_filename
    if path.exists():
        print(path.name, "already present")
        return
    with urlopen(scheme.source_url, timeout=30) as response:
        if not response.url.startswith("https://tribal.nic.in/"):
            raise ValueError("Unexpected redirect")
        raw = response.read(32_000_001)
    if len(raw) > 32_000_000 or not raw.startswith(b"%PDF-"):
        raise ValueError("Invalid PDF download")
    record = dict(source_url=scheme.source_url, sha256=digest(raw),
                  downloaded_at=datetime.now(UTC).isoformat())
    path.write_bytes(raw)
    path.with_suffix(".json").write_text(json.dumps(record, indent=2))
    print(path.name, record)


if __name__ == "__main__":
    import truststore
    truststore.inject_into_ssl()
    DOCUMENTS.mkdir(parents=True, exist_ok=True)
    for scheme in SCHEMES:
        try:
            download(scheme)
        except (OSError, ValueError) as exc:
            print(scheme.scheme_id, "MISSING_OFFICIAL_PDF", exc)

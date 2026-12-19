"""Download just the pinned multilingual E5 inference files."""
import hashlib
import os

import truststore

from backend.app.sources import ROOT

if __name__ == "__main__":
    truststore.inject_into_ssl()
    os.environ["HF_HUB_DISABLE_XET"] = "1"
    from huggingface_hub import snapshot_download

    folder = ROOT / "artifacts/e5"
    snapshot_download("intfloat/multilingual-e5-small",
                      revision="614241f622f53c4eeff9890bdc4f31cfecc418b3",
                      allow_patterns=["*.json", "*.model", "model.safetensors"],
                      ignore_patterns=["onnx/*", "openvino/*"], local_dir=folder)
    with (folder / "model.safetensors").open("rb") as file:
        sha = hashlib.file_digest(file, "sha256").hexdigest()
    if sha != "1a55775f53449dac10a2bcbc312469fac40b96d53198c407081a831f81c98477":
        raise ValueError("Unexpected E5 weights checksum")
    print("Verified", sha)

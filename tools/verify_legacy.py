"""Re-run the original audit on the frozen V1 sample without touching new rounds."""
import json

from docs.audit.check import audit
from mindtrace.settings import HOME, ROOT


def main():
    baseline = json.loads((ROOT / "docs/verification/baseline.json").read_text("utf8"))
    results = []
    for old in baseline:
        folder = HOME / old["id"]
        manifest = json.loads((folder / "manifest.json").read_text("utf8"))
        if manifest.get("schema") == 2:
            raise ValueError(f"非原始 V1 记录 {folder}")
        current = audit(folder)
        for field in ("alignment", "counts", "tic175", "medikit", "349", "351"):
            if old.get(field) != current.get(field):
                raise AssertionError(f"{folder}/{field} 与重构前不符")
        results.append(current)
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

from __future__ import annotations

import json

import requests

from google_auth import headers


def main() -> int:
    response = requests.get(
        "https://www.googleapis.com/drive/v3/about",
        params={"fields": "user,storageQuota"},
        headers=headers(),
        timeout=60,
    )
    response.raise_for_status()
    print(json.dumps(response.json(), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

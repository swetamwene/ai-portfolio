"""Create the private upload bucket. Prints the settings only, unless given --apply.

uv run --env-file ../../../.env python scripts/setup_bucket.py [--apply]
"""

import json
import os
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import limits  # noqa: E402

SETTINGS = {
    "id": limits.BUCKET,
    "name": limits.BUCKET,
    "public": False,
    "file_size_limit": limits.MAX_FILE_BYTES,
    "allowed_mime_types": sorted(limits.MIME_BY_EXTENSION.values()),
}

if __name__ == "__main__":
    print(json.dumps(SETTINGS, indent=2))
    if "--apply" not in sys.argv[1:]:
        print("Nothing changed. Run with --apply to create the bucket.")
        sys.exit()
    url = os.environ["SUPABASE_URL"].rstrip("/")
    key = os.environ["SUPABASE_SERVICE_ROLE_KEY"]
    headers = {"apikey": key}
    if key.startswith("eyJ"):
        headers["Authorization"] = f"Bearer {key}"
    response = httpx.post(f"{url}/storage/v1/bucket", headers=headers, json=SETTINGS, timeout=30)
    print(response.status_code, response.text)
    sys.exit(0 if response.is_success else 1)

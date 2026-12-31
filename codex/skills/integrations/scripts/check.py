"""Optional, fixed read checks. Never print provider data or credentials."""
import argparse
from base64 import b64encode
import http.client
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "scripts"))
from private_settings import service_settings

# Only the shared guides without their own client need HTTP checks here.
READS = {
    "backblaze": ("api.backblazeb2.com", "/b2api/v4/b2_authorize_account"),
    "cohere": ("api.cohere.com", "/v1/models?page_size=200"),
    "fireworks": ("api.fireworks.ai", "/inference/v1/models"),
    "namecom": ("api.name.com", "/v4/domains"),
    "pinecone": ("api.pinecone.io", "/indexes"),
    "wise": ("api.transferwise.com", "/v1/profiles"),
}

COMMANDS = {
    "railway": [ROOT / "bin/agent-with-settings", "railway", "railway", "status"],
    "sentry": ["sentry", "issue", "list", "--limit", "1"],
    "buffer": [sys.executable, ROOT / "scripts/buffer.py", "account"],
    "axiom": [sys.executable, ROOT / "scripts/axiom.py", "datasets"],
    "granola": [sys.executable, ROOT / "scripts/granola.py", "notes", "--limit", "1"],
    "langsmith": [sys.executable, ROOT / "scripts/langsmith.py", "sessions"],
}


def headers(service):
    values = service_settings(service)
    if service == "pinecone":
        return {"Api-Key": values["PINECONE_API_KEY"], "X-Pinecone-Api-Version": "2026-07"}
    if service in ("backblaze", "namecom"):
        pair = ("B2_KEY_ID", "B2_APPLICATION_KEY") if service == "backblaze" else (
            "NAMECOM_USERNAME", "NAMECOM_API_TOKEN")
        basic = b64encode(":".join(values[key] for key in pair).encode()).decode()
        return {"Authorization": "Basic " + basic}
    key = {"wise": "WISE_API_TOKEN", "cohere": "COHERE_API_KEY", "fireworks": "FIREWORKS_API_KEY"}[service]
    return {"Authorization": "Bearer " + values[key]}


def check(service):
    if service in READS:
        host, path = READS[service]
        auth = headers(service)
        connection = http.client.HTTPSConnection(host, timeout=20)
        try:
            connection.request("GET", path, headers=auth)
            status = connection.getresponse().status
            if not 200 <= status < 300:
                raise SystemExit(f"{service} returned HTTP {status}")
        finally:
            connection.close()
        return
    subprocess.run(COMMANDS[service], check=True, stdin=subprocess.DEVNULL,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("service", choices=[*READS, *COMMANDS])
    parser.add_argument("--read", action="store_true")
    args = parser.parse_args()
    if not args.read:
        print(f"Preview only. Use --read to check {args.service}.")
        return
    try:
        check(args.service)
    except (OSError, http.client.HTTPException, subprocess.CalledProcessError, ValueError):
        raise SystemExit(f"{args.service} read failed. Check dependencies and private settings.") from None
    print(f"{args.service} read succeeded.")


if __name__ == "__main__":
    main()

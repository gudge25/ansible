"""Build an Ansible inventory of XCP-ng hosts from Xen Orchestra.

The XO credentials (XOA_URL, XOA_USER, XOA_PASSWORD) are read from Infisical.
"""

import base64
import json
import os
import re
import ssl
import sys
import urllib.error
import urllib.request

from infisical_sdk import InfisicalSDKClient

GROUP = "xcp-ng-servers"
INVENTORY_PATH = os.environ.get(
    "INVENTORY_PATH", "/var/lib/semaphore/inventory/xcp-ng-servers.yml"
)


def read_xo_secrets():
    client = InfisicalSDKClient(host=os.environ["INFISICAL_HOST"])
    client.auth.universal_auth.login(
        os.environ["INFISICAL_UNIVERSAL_AUTH_CLIENT_ID"],
        os.environ["INFISICAL_UNIVERSAL_AUTH_CLIENT_SECRET"],
    )
    secrets = client.secrets.list_secrets(
        project_id=os.environ["INFISICAL_PROJECT_ID"],
        environment_slug="prod",
        secret_path="/xo",
    )
    values = {s.secretKey: s.secretValue for s in secrets.secrets}
    client.close()
    return values


def get_hosts(url, user, password):
    # The XO REST API is HTTP, even if the stored URL is a websocket one
    url = re.sub(r"^ws", "http", url.strip().rstrip("/"))
    if "://" not in url:
        url = "https://" + url

    token = base64.b64encode(f"{user}:{password}".encode()).decode()
    request = urllib.request.Request(
        f"{url}/rest/v0/hosts?fields=name_label,address",
        headers={
            "Authorization": f"Basic {token}",
            # Some proxies reject the default Python-urllib agent with a 403
            "User-Agent": "xo-inventory",
        },
    )

    context = ssl.create_default_context()
    if os.environ.get("XOA_INSECURE") == "1":  # self-signed certificate
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE

    try:
        with urllib.request.urlopen(request, timeout=30, context=context) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        # The response body says whether XO or a proxy in front of it refused
        body = error.read(500).decode(errors="replace")
        server = error.headers.get("Server")
        sys.exit(f"XO request failed: HTTP {error.code}, server {server}: {body}")


def build_inventory(hosts):
    lines = ["all:", "  children:", f"    {GROUP}:", "      hosts:"]
    used = set()
    for host in sorted(hosts, key=lambda h: h["name_label"].lower()):
        name = re.sub(r"[^A-Za-z0-9._-]+", "-", host["name_label"]).strip("-")
        name = name or host["address"]
        if name in used:  # two hosts with the same name in different pools
            name = f"{name}-{host['address']}"
        used.add(name)
        lines.append(f"        {json.dumps(name)}:")
        lines.append(f"          ansible_host: {json.dumps(host['address'])}")
    return "\n".join(lines) + "\n"


def main():
    secrets = read_xo_secrets()
    hosts = get_hosts(
        secrets["XOA_URL"], secrets["XOA_USER"], secrets["XOA_PASSWORD"]
    )
    if not hosts:
        sys.exit("XO returned no hosts, inventory left unchanged")

    inventory = build_inventory(hosts)
    print(inventory)

    with open(INVENTORY_PATH, "w") as file:
        file.write(inventory)
    print(f"Wrote {len(hosts)} hosts to {INVENTORY_PATH}")


if __name__ == "__main__":
    main()

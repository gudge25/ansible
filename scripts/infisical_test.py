import os
from infisical_sdk import InfisicalSDKClient

client = InfisicalSDKClient(host=os.environ["INFISICAL_HOST"])
client.auth.universal_auth.login(
    os.environ["INFISICAL_UNIVERSAL_AUTH_CLIENT_ID"],
    os.environ["INFISICAL_UNIVERSAL_AUTH_CLIENT_SECRET"],
)

secrets = client.secrets.list_secrets(
    project_id=os.environ["INFISICAL_PROJECT_ID"],
    environment_slug="dev",
    secret_path="/zabbix",
)

# Print names only, so values don't end up in the task log
for s in secrets.secrets:
    print(s.secretKey)

client.close()

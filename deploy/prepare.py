"""Generate private compose secrets once. Refuse to replace any existing set."""
import base64
from pathlib import Path
import secrets
import os
root=Path(__file__).resolve().parents[1]/".state"/"deploy"
root.mkdir(parents=True,exist_ok=False,mode=0o700)
app=secrets.token_hex(32)
redis=secrets.token_hex(32)
for name,value in {
    "app_password":app,
    "db_password":secrets.token_hex(32),
    "dsn":f"dbname=bloodjango user=bloodjango host=postgres password={app}",
    "redis_conf":f"requirepass {redis}\nsave \"\"\nappendonly no\nmaxmemory 128mb\nmaxmemory-policy allkeys-lru\n",
    "redis_url":f"redis://:{redis}@redis:6379/0",
    "master":base64.urlsafe_b64encode(secrets.token_bytes(32)).decode()
}.items():
    path=root/name
    path.write_text(value,encoding="ascii")
    # Compose file mounts retain host modes. The parent is accessible only to the operator.
    if os.name=="posix":path.chmod(0o444)
print("Secrets created in .state/deploy. Back up the directory privately.")

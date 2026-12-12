from pathlib import Path
from secrets import token_hex
p = Path(__file__).resolve().parent / ".env"
with p.open("x", encoding="utf-8") as f:
    for key in ("DJANGO_SECRET_KEY", "OTP_PEPPER", "POSTGRES_PASSWORD"):
        f.write(f"{key}={token_hex(32)}\n")
print("Created local .env; keep it private.")

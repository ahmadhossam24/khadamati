"""Dependency-free OTP primitives. The pepper is never stored in PostgreSQL."""
import hashlib
import hmac
import secrets

CODE_LENGTH = 6

def generate_code():
    return f"{secrets.randbelow(10 ** CODE_LENGTH):0{CODE_LENGTH}d}"

def valid_code_format(code):
    return isinstance(code, str) and len(code) == CODE_LENGTH and code.isascii() and code.isdigit()

def digest_code(pepper, challenge_id, phone, code):
    data = f"otp:v1:{challenge_id}:{phone}:{code}".encode()
    return hmac.new(pepper.encode(), data, hashlib.sha256).hexdigest()

def matches_code(pepper, challenge_id, phone, code, digest):
    return valid_code_format(code) and hmac.compare_digest(digest_code(pepper, challenge_id, phone, code), digest)

def bucket_digest(pepper, kind, value):
    return hmac.new(pepper.encode(), f"limit:v1:{kind}:{value}".encode(), hashlib.sha256).hexdigest()

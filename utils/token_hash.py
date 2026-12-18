import hashlib
import hmac


def hash_token(token: str) -> str:
    """Hash refresh tokens before storing them in the database."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def hash_otp(email: str, purpose: str, otp: str, secret: str) -> str:
    """Hash OTPs with server-side secret so raw codes are never stored."""
    message = f"{email.strip().lower()}:{purpose}:{otp}".encode("utf-8")
    return hmac.new(secret.encode("utf-8"), message, hashlib.sha256).hexdigest()


def verify_otp_hash(email: str, purpose: str, otp: str, secret: str, expected_hash: str) -> bool:
    candidate = hash_otp(email=email, purpose=purpose, otp=otp, secret=secret)
    return hmac.compare_digest(candidate, expected_hash)
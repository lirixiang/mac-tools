import hashlib
import hmac
import os
import secrets
import time
from typing import Optional

from fastapi import HTTPException, Request

SESSION_COOKIE = "qh_session"
SESSION_TTL = 7 * 24 * 3600
DEFAULT_PASSWORD = "lirixiang520"


class Auth:
    """简单的密码登录：校验通过后签发 HMAC 签名的会话 token。"""

    def __init__(self, password: Optional[str] = None, ttl: int = SESSION_TTL):
        self.password = password or os.environ.get("QINGHUA_PASSWORD", DEFAULT_PASSWORD)
        self.ttl = ttl
        self._secret = secrets.token_bytes(32)

    def _sign(self, payload: str) -> str:
        return hmac.new(self._secret, payload.encode(), hashlib.sha256).hexdigest()

    def make_token(self) -> str:
        expires = str(int(time.time()) + self.ttl)
        return f"{expires}.{self._sign(expires)}"

    def verify(self, token: Optional[str]) -> bool:
        if not token or "." not in token:
            return False
        expires, signature = token.split(".", 1)
        if not expires.isdigit() or int(expires) < time.time():
            return False
        return hmac.compare_digest(signature, self._sign(expires))

    def check_password(self, password: str) -> bool:
        return hmac.compare_digest(password.encode(), self.password.encode())


def require_auth(auth: Auth):
    async def dependency(request: Request):
        if not auth.verify(request.cookies.get(SESSION_COOKIE)):
            raise HTTPException(status_code=401, detail="未登录")

    return dependency

import time
from typing import Dict, Optional
import requests
try:
    from . import config
except ImportError:
    import config

class AthenaAuthManager:
    """
    Manages OAuth 2.0 Client Credentials authentication for athenahealth API.
    Caches bearer tokens in memory and automatically refreshes prior to expiration.
    """
    def __init__(
        self,
        client_id: Optional[str] = None,
        client_secret: Optional[str] = None,
        auth_url: Optional[str] = None
    ):
        self.client_id = client_id or config.ATHENA_CLIENT_ID
        self.client_secret = client_secret or config.ATHENA_CLIENT_SECRET
        self.auth_url = auth_url or config.ATHENA_AUTH_URL
        self._access_token: Optional[str] = None
        self._expires_at: float = 0.0

    def get_token(self) -> str:
        """Returns a valid Bearer token, refreshing automatically if expired."""
        now = time.time()
        # Refresh if token expires in less than 60 seconds
        if not self._access_token or (self._expires_at - now) < 60:
            self._authenticate()
        return self._access_token

    def _authenticate(self):
        if not self.client_id or not self.client_secret:
            raise ValueError(
                "Missing ATHENA_CLIENT_ID or ATHENA_CLIENT_SECRET. "
                "Register at developer.athenahealth.com and set in .env"
            )

        data = {
            "grant_type": "client_credentials",
            "scope": "athena/service/athenaone"
        }
        resp = requests.post(
            self.auth_url,
            auth=(self.client_id, self.client_secret),
            data=data,
            timeout=10
        )
        if resp.status_code != 200:
            raise RuntimeError(
                f"athenahealth OAuth failed ({resp.status_code}): {resp.text}"
            )

        payload = resp.json()
        self._access_token = payload.get("access_token")
        expires_in = float(payload.get("expires_in", 3600))
        self._expires_at = time.time() + expires_in

    def get_auth_headers(self) -> Dict[str, str]:
        """Returns standard HTTP Authorization headers for athenaOne requests."""
        token = self.get_token()
        return {
            "Authorization": f"Bearer {token}",
            "Accept": "application/json"
        }

import time
import requests
from dataclasses import dataclass


@dataclass
class HttpClient:
    timeout_s: int = 30
    sleep_s: float = 0.2
    user_agent: str = "kamer-scraper/0.1"

    def get_text(self, url: str) -> bytes:
        headers = {"User-Agent": self.user_agent}

        r = requests.get(url, headers=headers, timeout=self.timeout_s)
        r.raise_for_status()

        time.sleep(self.sleep_s)

        return r.content   # 🔥 raw bytes teruggeven
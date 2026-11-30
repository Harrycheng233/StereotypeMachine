import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent


@dataclass
class Settings:
    mode: str = 'mock'
    device_url: str = 'http://192.168.1.100'
    timeout: float = 8
    poll_interval: float = 1

    def __post_init__(self):
        if self.mode not in {'mock', 'device'}:
            raise ValueError('STM_MODE 必须为 mock 或 device')
        url = urlparse(self.device_url)
        if url.scheme not in {'http', 'https'} or not url.hostname or url.username or url.password or url.query or url.fragment:
            raise ValueError('ESP32_URL 必须为不含凭据的 HTTP 地址')
        if self.timeout <= 0 or self.poll_interval < 0.1:
            raise ValueError('超时必须大于 0，轮询间隔至少 0.1 秒')

    @classmethod
    def from_env(cls):
        load_dotenv(ROOT / '.env')
        return cls(os.getenv('STM_MODE', 'mock'), os.getenv('ESP32_URL', 'http://192.168.1.100').rstrip('/'),
                   float(os.getenv('STM_TIMEOUT', '8')), float(os.getenv('STM_POLL_INTERVAL', '1')))

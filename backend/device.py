"""ESP32 HTTP 协议与无硬件替身；不自动重试会产生副作用的控制请求。"""
import io

import httpx
from PIL import Image, UnidentifiedImageError


class DeviceError(Exception):
    pass


def validate_jpeg(data):
    try:
        with Image.open(io.BytesIO(data)) as image:
            if image.format != 'JPEG':
                raise DeviceError('设备返回的不是 JPEG')
            image.verify()
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise DeviceError('JPEG 损坏或无效') from exc
    return data


class ESP32Device:
    def __init__(self, url, timeout=8, transport=None):
        self.client = httpx.AsyncClient(base_url=url, timeout=timeout, follow_redirects=False,
                                        transport=transport, trust_env=False)

    async def request(self, path, control=False):
        try:
            response = await self.client.get(path, headers={'Cache-Control': 'no-cache'})
            if not (control and response.status_code == 303):
                response.raise_for_status()
            return response
        except httpx.HTTPError as exc:
            raise DeviceError('设备请求失败：' + type(exc).__name__) from exc

    async def status(self):
        response = await self.request('/status')
        try:
            value = response.json()
            if (type(value['scans']) is not int or value['scans'] < 0
                    or type(value['busy']) is not bool or value['rotate'] not in (0, 90, 180, 270)):
                raise ValueError()
            return {key: value[key] for key in ('scans', 'busy', 'rotate')}
        except (ValueError, KeyError, TypeError) as exc:
            raise DeviceError('设备状态格式无效') from exc

    async def photo(self, live=False):
        return validate_jpeg((await self.request('/live.jpg' if live else '/photo.jpg')).content)

    async def control(self, action):
        if action not in {'scan', 'rotate', 'screen'}:
            raise DeviceError('未知控制指令')
        await self.request('/' + action, control=True)

    async def close(self):
        await self.client.aclose()


class MockDevice:
    def __init__(self):
        self.scans = 0
        self.rotate = 0
        self.screen = 0
        self.pattern_bits = '10100101'
        self.scan_bits = self.pattern_bits

    async def status(self):
        return dict(scans=self.scans, busy=False, rotate=self.rotate)

    async def control(self, action):
        if action == 'screen':
            self.screen = (self.screen + 90) % 360
        elif action in {'scan', 'rotate'}:
            if action == 'rotate':
                self.rotate = (self.rotate + 90) % 360
            self.scans += 1
            self.scan_bits = self.pattern_bits
        else:
            raise DeviceError('未知控制指令')

    async def photo(self, live=False):
        if not live and not self.scans:
            raise DeviceError('尚未扫描')
        from .optical import render_pattern
        pattern = render_pattern(self.pattern_bits if live else self.scan_bits)
        pattern.thumbnail((310, 220), Image.Resampling.LANCZOS)
        image = Image.new('RGB', (320, 240), 'white')
        image.paste(pattern, ((320 - pattern.width) // 2, (240 - pattern.height) // 2))
        output = io.BytesIO()
        image.rotate(-self.rotate, expand=True).save(output, 'JPEG')
        return output.getvalue()

    async def close(self):
        pass

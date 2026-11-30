import asyncio
from datetime import datetime, timezone

from .device import DeviceError


class ScannerService:
    def __init__(self, device, mode, on_photo=None):
        self.device = device
        self.lock = asyncio.Lock()
        self.photo = None
        self.accepted = None
        self.observed = None
        self.epoch = 0
        self.on_photo = on_photo
        self.state = dict(mode=mode, connected=False, device=None, error=None,
                          revision=0, captured_at=None, photo_scan=None, missed_scans=0)

    async def poll_locked(self):
        status = await self.device.status()
        count = status['scans']
        if self.observed is not None and count < self.observed:
            self.epoch += 1
            self.photo = None
            self.accepted = None
            self.state.update(photo_scan=None, captured_at=None)
        self.observed = count
        self.state.update(connected=True, device=status, error=None)
        key = (self.epoch, count)
        if count and not status['busy'] and key != self.accepted:
            photo = await self.device.photo()
            # 旧固件没有照片 ID：下载前后复核计数，避免把下一次照片归到上一次。
            after = await self.device.status()
            if after['scans'] != count or after['busy']:
                raise DeviceError('下载期间扫描计数变化，等待下一轮获取最新照片')
            previous = self.accepted[1] if self.accepted else 0
            self.state['missed_scans'] += max(0, count - previous - 1)
            self.photo = photo
            self.accepted = key
            self.state.update(revision=self.state['revision'] + 1, photo_scan=count,
                              captured_at=datetime.now(timezone.utc).isoformat())
            if self.on_photo:
                await self.on_photo(photo, self.state['revision'])

    async def poll(self):
        async with self.lock:
            try:
                await self.poll_locked()
            except DeviceError as exc:
                self.state.update(connected=False, error=str(exc))

    async def control(self, action):
        if self.lock.locked():
            raise DeviceError('设备通信中，请稍后重试')
        async with self.lock:
            try:
                await self.device.control(action)
                await self.poll_locked()
            except DeviceError as exc:
                self.state.update(connected=False, error=str(exc))
                raise

    async def live(self):
        if self.lock.locked():
            raise DeviceError('设备通信中，请稍后重试')
        async with self.lock:
            return await self.device.photo(live=True)

import asyncio

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.config import Settings
from backend.device import DeviceError, ESP32Device, MockDevice
from backend.main import create_app
from backend.service import ScannerService


def test_mock_end_to_end():
    with TestClient(create_app(Settings(), MockDevice())) as client:
        assert client.get('/').status_code == 200
        assert client.get('/api/photo.jpg').status_code == 404
        assert client.post('/api/scan').json()['photo_scan'] == 1
        photo = client.get('/api/photo.jpg')
        assert photo.headers['content-type'] == 'image/jpeg'
        assert photo.content.startswith(b'\xff\xd8')
        assert client.post('/api/rotate').json()['device']['rotate'] == 90
        assert client.post('/api/screen').json()['device']['scans'] == 2
        assert client.get('/api/live.jpg').status_code == 200
        assert client.post('/api/unknown').status_code == 404


def test_poll_retry_duplicate_reboot_and_reconnect():
    async def scenario():
        class Unreliable(MockDevice):
            fail = False
            offline = False

            async def status(self):
                if self.offline:
                    raise DeviceError('offline')
                return await super().status()

            async def photo(self, live=False):
                if self.fail:
                    raise DeviceError('download failed')
                return await super().photo(live)

        device = Unreliable()
        service = ScannerService(device, 'mock')
        await device.control('scan')
        device.fail = True
        await service.poll()
        assert service.accepted is None
        device.fail = False
        await service.poll()
        await service.poll()
        assert service.state['revision'] == 1
        device.offline = True
        await service.poll()
        assert not service.state['connected']
        device.offline = False
        await service.poll()
        assert service.state['connected']
        device.scans = 0
        await service.poll()
        assert service.photo is None
        await device.control('scan')
        await service.poll()
        assert service.state['revision'] == 2
        device.scans = 4
        await service.poll()
        assert service.state['missed_scans'] == 2
    asyncio.run(scenario())


def test_real_protocol_redirect_timeout_invalid_payload():
    async def scenario():
        paths = []
        def handler(request):
            paths.append(request.url.path)
            if request.url.path == '/scan':
                return httpx.Response(303, headers={'Location': '/'})
            if request.url.path == '/status':
                return httpx.Response(200, json={'scans': 2, 'busy': False, 'rotate': 90})
            return httpx.Response(200, content=b'not a jpeg')
        device = ESP32Device('http://scanner', transport=httpx.MockTransport(handler))
        await device.control('scan')
        assert paths == ['/scan']
        assert (await device.status())['scans'] == 2
        with pytest.raises(DeviceError):
            await device.photo()
        await device.close()
        def timeout(request):
            raise httpx.ReadTimeout('timeout', request=request)
        device = ESP32Device('http://scanner', transport=httpx.MockTransport(timeout))
        with pytest.raises(DeviceError):
            await device.status()
        await device.close()
        device = ESP32Device('http://scanner', transport=httpx.MockTransport(lambda r: httpx.Response(200, json={'scans': '2'})))
        with pytest.raises(DeviceError):
            await device.status()
        await device.close()
    asyncio.run(scenario())


def test_changing_counter_does_not_accept_wrong_photo():
    async def scenario():
        class Racing(MockDevice):
            async def photo(self, live=False):
                result = await super().photo(live)
                self.scans += 1
                return result
        device = Racing()
        await device.control('scan')
        service = ScannerService(device, 'mock')
        await service.poll()
        assert service.photo is None
        assert service.state['revision'] == 0
    asyncio.run(scenario())

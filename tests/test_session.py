import asyncio
import io

from fastapi.testclient import TestClient
from PIL import Image

from backend.config import Settings
from backend.device import MockDevice
from backend.main import create_app
from backend.session import ParticipantSession
from tests.test_vision import camera_image, jpeg


def test_mock_questionnaire_scan_reset_and_stale_photo():
    app = create_app(Settings(), MockDevice())
    with TestClient(app) as client:
        assert client.get('/debug').status_code == 200
        assert client.get('/api/config/optical').json()['cells']['count'] == 8
        assert len(client.get('/api/questions').json()['questions']) == 8
        client.post('/api/scan')  # 进入会话前的旧照片
        assert client.get('/api/session').json()['result'] is None
        client.post('/api/session/start')
        armed = client.post('/api/session/ready').json()
        assert armed['state'] == 'awaiting_scan' and armed['result'] is None
        assert client.post('/api/mock/scan', json={'bits':'invalid'}).status_code == 422
        result = client.post('/api/mock/scan', json={'bits':'00101101'}).json()
        assert result['state'] == 'result'
        assert result['result']['binary'] == '00101101'
        assert result['result']['source']['mode'] == 'mock'
        assert result['result']['temporary'] is False
        assert result['result']['record_id'].startswith('BE08-')
        assert result['result']['decision'] in {'ENTRY PERMITTED','ENTRY DENIED'}
        debug = client.get('/api/debug/classification').json()
        assert debug['result']['binary'] == '00101101'
        assert debug['config']['rules']['decision']['permitted_total_min'] == 5
        assert client.post('/api/mock/scan', json={'bits':'11111111'}).status_code == 409
        reset = client.post('/api/session/reset').json()
        assert reset['state'] == 'standby' and reset['result'] is None and reset['decode'] is None
        assert client.get('/api/photo.jpg').status_code == 404
        client.post('/api/session/start')
        assert client.post('/api/session/ready').json()['result'] is None


def test_device_mode_cannot_bypass_optical_decode_or_use_upload_result():
    class FixedPhoto(MockDevice):
        async def photo(self, live=False):
            return jpeg(camera_image('10011001'))
    with TestClient(create_app(Settings(mode='device'), FixedPhoto())) as client:
        client.post('/api/session/start')
        client.post('/api/session/ready', json={'bits':'00000000'})
        assert client.post('/api/mock/scan', json={'bits':'11111111'}).status_code == 403
        uploaded = client.post('/api/debug/decode', content=jpeg(camera_image('01010101'))).json()
        assert uploaded['ok']
        assert client.get('/api/session').json()['result'] is None
        assert client.post('/api/classify', json={'bits':'11111111'}).status_code == 404
        client.post('/api/scan')
        result = client.get('/api/session').json()['result']
        assert result['binary'] == '10011001'
        assert result['source']['mode'] == 'device'
        assert len(result['source']['photo_sha256']) == 64
        assert result['profile_code'] == '1011'
        assert result['classification'] == 'The Adaptive Loyalist'
        assert result['decision'] == 'ENTRY PERMITTED'


def test_failed_decode_requires_new_scan_and_reset_discards_work():
    async def scenario():
        session = ParticipantSession('device')
        session.start(); session.arm(1)
        await session.on_photo(jpeg(Image.new('RGB', (320,240), 'black')), 2)
        assert session.state == 'awaiting_scan' and session.result is None
        await session.on_photo(jpeg(camera_image('00000001')), 3)
        assert session.state == 'result' and session.result['binary'] == '00000001'
        session.start(); session.arm(3)
        task = asyncio.create_task(session.on_photo(jpeg(camera_image('11111111')), 4))
        await asyncio.sleep(0)
        session.reset()
        await task
        assert session.state == 'standby' and session.result is None
    asyncio.run(scenario())

import asyncio
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from .config import ROOT, Settings
from .device import DeviceError, ESP32Device, MockDevice
from .service import ScannerService
from .session import ParticipantSession
from .optical import pattern_config
from .vision import decode_photo
from .classifier import ClassificationEngine


class MockScanBody(BaseModel):
    model_config = ConfigDict(extra='forbid')
    bits: str = Field(pattern='^[01]{8}$')


def create_app(settings=None, device=None):
    settings = settings or Settings.from_env()
    engine = ClassificationEngine()
    session = ParticipantSession(settings.mode, engine)
    scanner = ScannerService(device or (MockDevice() if settings.mode == 'mock' else
                             ESP32Device(settings.device_url, settings.timeout)), settings.mode, session.on_photo)

    @asynccontextmanager
    async def lifespan(app):
        async def watch():
            while True:
                await scanner.poll()
                await asyncio.sleep(settings.poll_interval)
        task = asyncio.create_task(watch())
        try:
            yield
        finally:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
            await scanner.device.close()

    app = FastAPI(title='Stereotype Machine · Phase 04 / FORM BE–08', lifespan=lifespan)
    app.state.scanner = scanner
    app.state.session = session
    app.state.upload_diagnostic = None

    @app.middleware('http')
    async def no_cache(request, call_next):
        response = await call_next(request)
        response.headers['Cache-Control'] = 'no-store'
        return response

    @app.get('/')
    async def index():
        return FileResponse(ROOT / 'frontend/index.html')

    @app.get('/debug')
    async def debug():
        return FileResponse(ROOT / 'frontend/debug.html')

    @app.get('/api/config/optical')
    async def optical_config():
        return pattern_config()

    @app.get('/api/questions')
    async def questions():
        return engine.public_questions()

    @app.get('/api/debug/classification')
    async def classification_debug():
        return dict(config=engine.debug_config(), result=session.result)

    @app.get('/api/session')
    async def get_session():
        return session.public()

    @app.post('/api/session/start')
    async def start_session():
        session.start()
        app.state.upload_diagnostic = None
        scanner.photo = None
        scanner.state.update(photo_scan=None, captured_at=None)
        return session.public()

    @app.post('/api/session/reset')
    async def reset_session():
        session.reset()
        app.state.upload_diagnostic = None
        scanner.photo = None
        scanner.state.update(photo_scan=None, captured_at=None)
        return session.public()

    @app.post('/api/session/ready')
    async def ready_session():
        async with scanner.lock:
            try:
                # 先同步设备旧计数和旧照片，之后才建立等待基线。
                await scanner.poll_locked()
                if scanner.state['device']['busy']:
                    raise DeviceError('设备正忙，请稍后再生成编码')
                session.arm(scanner.state['revision'])
            except DeviceError as exc:
                raise HTTPException(503, str(exc)) from exc
            except ValueError as exc:
                raise HTTPException(409, str(exc)) from exc
        return session.public()

    @app.post('/api/mock/scan')
    async def mock_scan(body: MockScanBody):
        if settings.mode != 'mock' or not isinstance(scanner.device, MockDevice):
            raise HTTPException(403, '实体设备模式禁止模拟答案')
        if session.state != 'awaiting_scan':
            raise HTTPException(409, '请先完成问卷并进入等待扫描')
        async with scanner.lock:
            scanner.device.pattern_bits = body.bits
            await scanner.device.control('scan')
            await scanner.poll_locked()
        return session.public()

    @app.get('/api/debug/decode')
    async def debug_decode():
        return session.diagnostic.public() if session.diagnostic else None

    @app.post('/api/debug/decode')
    async def debug_upload(request: Request):
        # 调试上传独立于正式会话，绝不触发分类；内存处理，不落盘。
        data = bytearray()
        async for chunk in request.stream():
            data.extend(chunk)
            if len(data) > 5 * 1024 * 1024:
                raise HTTPException(413, 'JPEG 最大 5 MB')
        diagnostic = await asyncio.to_thread(decode_photo, bytes(data))
        app.state.upload_diagnostic = diagnostic
        return diagnostic.public()

    @app.get('/api/debug/image/{kind}')
    async def debug_image(kind: str, source: str = 'scan'):
        if source not in {'scan', 'upload'}:
            raise HTTPException(400, '未知图像来源')
        diagnostic = session.diagnostic if source == 'scan' else app.state.upload_diagnostic
        if not diagnostic or kind not in diagnostic.images:
            raise HTTPException(404, '暂无此调试图像')
        return Response(diagnostic.images[kind], media_type='image/jpeg')

    @app.get('/api/status')
    async def status():
        return scanner.state

    @app.get('/api/photo.jpg')
    async def photo():
        if scanner.photo is None:
            raise HTTPException(404, '尚无已获取的扫描照片')
        return Response(scanner.photo, media_type='image/jpeg', headers={'Cache-Control': 'no-store'})

    @app.get('/api/live.jpg')
    async def live():
        try:
            return Response(await scanner.live(), media_type='image/jpeg', headers={'Cache-Control': 'no-store'})
        except DeviceError as exc:
            raise HTTPException(503, str(exc)) from exc

    @app.post('/api/{action}')
    async def control(action: str):
        if action not in {'scan', 'rotate', 'screen'}:
            raise HTTPException(404, '未知控制指令')
        try:
            await scanner.control(action)
            return scanner.state
        except DeviceError as exc:
            raise HTTPException(503, str(exc)) from exc

    app.mount('/static', StaticFiles(directory=ROOT / 'frontend'), name='static')
    return app


app = create_app()

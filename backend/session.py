import asyncio
import hashlib
import uuid

from .classifier import ClassificationEngine, DecodedScan
from .vision import decode_photo


class ParticipantSession:
    """单机单参与者；问卷答案留在浏览器，服务端不接收真实模式答案。"""
    def __init__(self, mode, engine=None):
        self.mode = mode
        self.engine = engine or ClassificationEngine()
        self.diagnostic = None
        self.reset()

    def reset(self):
        self.id = uuid.uuid4().hex
        self.state = 'standby'
        self.baseline = None
        self.attempts = 0
        self.result = None
        self.error = None
        self.diagnostic = None

    def start(self):
        self.reset()
        self.state = 'questionnaire'

    def arm(self, revision):
        if self.state != 'questionnaire':
            raise ValueError('当前会话不能进入等待扫描，请开始新问卷')
        self.baseline = revision
        self.state = 'awaiting_scan'

    def public(self):
        return dict(id=self.id, state=self.state, mode=self.mode, attempts=self.attempts,
                    error=self.error, result=self.result,
                    decode=self.diagnostic.public() if self.diagnostic else None)

    async def on_photo(self, photo, revision):
        session_id = self.id
        eligible = self.state == 'awaiting_scan' and revision > self.baseline
        if eligible:
            self.state, self.error = 'decoding', None
            self.attempts += 1
        diagnostic = await asyncio.to_thread(decode_photo, photo)
        if self.id != session_id:
            return
        self.diagnostic = diagnostic
        if not eligible:
            return
        if not diagnostic.ok:
            self.state, self.error = 'awaiting_scan', diagnostic.error
            return
        self.state = 'classification'
        # 给轮询客户端一次展示状态的机会；不制造强制等待时间。
        await asyncio.sleep(0)
        if self.id != session_id:
            return
        self.result = self.engine.classify(DecodedScan(diagnostic.bits, revision,
                               hashlib.sha256(photo).hexdigest(), self.mode))
        self.result['record_id'] = f"BE08-{session_id[:12].upper()}-{revision:04d}"
        self.state = 'result'

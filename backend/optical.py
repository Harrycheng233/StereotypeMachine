"""共享编码规范。Python 渲染器仅用于 Mock 和合成测试。"""
import json
from functools import lru_cache
from PIL import Image, ImageDraw

from .config import ROOT


@lru_cache
def pattern_config():
    return json.loads((ROOT / 'config/optical_pattern.json').read_text(encoding='utf-8'))


def validate_bits(bits):
    if not isinstance(bits, str) or len(bits) != 8 or set(bits) - {'0', '1'}:
        raise ValueError('需要八位 0/1 字符串')
    return bits


def cell_rectangles(config=None):
    cell = (config or pattern_config())['cells']
    return [(cell['x'] + i * (cell['width'] + cell['gap']), cell['y'],
             cell['width'], cell['height']) for i in range(cell['count'])]


def render_pattern(bits, config=None):
    validate_bits(bits)
    c = config or pattern_config()
    w, h, q, b = c['width'], c['height'], c['quiet_zone'], c['border']
    image = Image.new('RGB', (w + q * 2, h + q * 2), 'white')
    draw = ImageDraw.Draw(image)
    draw.rectangle((q, q, q + w - 1, q + h - 1), fill='black')
    draw.rectangle((q + b, q + b, q + w - b - 1, q + h - b - 1), fill='white')
    for rect, bit in [(r, bit) for r, bit in zip(cell_rectangles(c), bits)] + [
        ((m['x'], m['y'], m['width'], m['height']), str(m['bit'])) for m in c['markers']
    ]:
        x, y, rw, rh = rect
        if bit == '1':
            draw.rectangle((q + x, q + y, q + x + rw - 1, q + y + rh - 1), fill='black')
    return image

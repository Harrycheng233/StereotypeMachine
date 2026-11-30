"""低密度屏幕编码解码；失败不返回可供分类的 bits。"""
from dataclasses import dataclass, field

import cv2
import numpy as np

from .optical import cell_rectangles, pattern_config


@dataclass
class DecodeResult:
    ok: bool = False
    bits: str | None = None
    error: str | None = None
    quality: dict = field(default_factory=dict)
    cells: list = field(default_factory=list)
    corners: list = field(default_factory=list)
    images: dict = field(default_factory=dict, repr=False)

    def public(self):
        return dict(ok=self.ok, bits=self.bits, error=self.error, quality=self.quality,
                    cells=self.cells, corners=self.corners)


def _patch(image, rect, inset=0.22):
    x, y, w, h = rect
    return image[int(y + h * inset):int(y + h * (1 - inset)),
                 int(x + w * inset):int(x + w * (1 - inset))]


def _jpeg(image):
    return cv2.imencode('.jpg', image)[1].tobytes()


def decode_photo(data, config=None):
    c = config or pattern_config()
    d = c['decoder']
    result = DecodeResult(error='未找到完整编码外框，请对准屏幕并保留四周白边')
    if not data or len(data) > 5 * 1024 * 1024:
        result.error = '图像为空或超过 5 MB'
        return result
    # 先读尺寸，防止解压超大图；只接受摄像头使用的 JPEG。
    from PIL import Image, UnidentifiedImageError
    import io
    try:
        with Image.open(io.BytesIO(data)) as probe:
            if probe.format != 'JPEG' or probe.width * probe.height > 12_000_000:
                result.error = '需要不超过 1200 万像素的 JPEG'
                return result
            probe.verify()
    except (OSError, ValueError, UnidentifiedImageError, Image.DecompressionBombError):
        result.error = '图像无效，需要 JPEG 照片'
        return result
    image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        result.error = 'JPEG 无法解码'
        return result
    height, width = image.shape[:2]
    if max(height, width) > 1600:
        image = cv2.resize(image, None, fx=1600 / max(height, width), fy=1600 / max(height, width))
        height, width = image.shape[:2]
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    enhanced = cv2.createCLAHE(clipLimit=2, tileGridSize=(8, 8)).apply(gray)
    blurred = cv2.GaussianBlur(enhanced, (3, 3), 0)
    _, global_mask = cv2.threshold(blurred, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)
    adaptive = cv2.adaptiveThreshold(blurred, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                                     cv2.THRESH_BINARY_INV, 31, 9)
    result.images = {'original': _jpeg(image), 'threshold': _jpeg(global_mask)}
    contours = []
    for mask in (global_mask, adaptive):
        contours += list(cv2.findContours(mask, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)[0])
    candidates = []
    for contour in sorted(contours, key=cv2.contourArea, reverse=True):
        area = cv2.contourArea(contour)
        if area < width * height * d['min_area_fraction']:
            continue
        perimeter = cv2.arcLength(contour, True)
        quad = cv2.approxPolyDP(contour, perimeter * 0.025, True)
        if len(quad) != 4 or not cv2.isContourConvex(quad):
            continue
        points = quad.reshape(4, 2).astype(np.float32)
        if (points[:, 0].min() <= 1 or points[:, 1].min() <= 1
                or points[:, 0].max() >= width - 2 or points[:, 1].max() >= height - 2):
            continue
        center = points.mean(axis=0)
        points = points[np.argsort(np.arctan2(points[:, 1] - center[1], points[:, 0] - center[0]))]
        if any(np.max(np.abs(points - other)) < 4 for other in candidates):
            continue
        candidates.append(points)
        if len(candidates) == 12:
            break
    destination = np.float32([[0, 0], [c['width'] - 1, 0],
                              [c['width'] - 1, c['height'] - 1], [0, c['height'] - 1]])
    valid = []
    best_stage = 0
    for points in candidates:
        for turn in range(4):
            source = np.roll(points, -turn, axis=0)
            edge_w = min(np.linalg.norm(source[1] - source[0]), np.linalg.norm(source[2] - source[3]))
            edge_h = min(np.linalg.norm(source[3] - source[0]), np.linalg.norm(source[2] - source[1]))
            if edge_w < d['min_long_edge_px'] or edge_h < d['min_short_edge_px']:
                continue
            warp = cv2.warpPerspective(gray, cv2.getPerspectiveTransform(source, destination),
                                       (c['width'], c['height']))
            b, w, h = c['border'], c['width'], c['height']
            border_patches = [warp[3:b-3, b:w-b], warp[h-b+3:h-3, b:w-b],
                              warp[b:h-b, 3:b-3], warp[b:h-b, w-b+3:w-3]]
            black = float(np.median(np.concatenate([p.ravel() for p in border_patches])))
            white = float(np.median(np.concatenate([_patch(warp, r).ravel() for r in c['white_references']])))
            contrast = white - black
            if contrast < d['min_contrast']:
                continue
            norm = np.clip((warp.astype(np.float32) - black) / contrast, 0, 1)
            # 每条外框都应大体连续，拒绝裁切、内框与普通矩形。
            if any(float(np.mean((p - black) / contrast < 0.5)) < 0.82 for p in border_patches):
                continue
            markers = [float(np.mean(_patch(norm, (m['x'], m['y'], m['width'], m['height'])) < 0.5))
                       for m in c['markers']]
            if any((ratio < d['min_black_ratio'] if m['bit'] else ratio > d['max_white_ratio'])
                   for ratio, m in zip(markers, c['markers'])):
                continue
            native = cv2.resize(warp, (max(1, int(edge_w)), max(1, int(edge_h))))
            sharpness = float(cv2.Laplacian(native, cv2.CV_32F).var())
            cells, bits = [], []
            error = None
            for i, rect in enumerate(cell_rectangles(c)):
                patch = _patch(norm, rect, d['sample_inset'])
                ratio = float(np.mean(patch < 0.5))
                darkness = float(1 - np.mean(patch))
                bit = ('1' if ratio >= d['min_black_ratio'] and darkness >= d['min_mean_black'] else
                       '0' if ratio <= d['max_white_ratio'] and darkness <= d['max_mean_white'] else None)
                cells.append(dict(index=i + 1, black_ratio=round(ratio, 4),
                                  darkness=round(darkness, 4), bit=bit, rect=list(rect)))
                bits.append(bit)
            if sharpness < d['min_sharpness']:
                error = '图像模糊，请稳住设备并调整拍摄距离后重扫'
            elif any(bit is None for bit in bits):
                error = '数据单元不确定，可能有反光或刷新条纹，请调整角度后重扫'
            overlay = cv2.cvtColor(warp, cv2.COLOR_GRAY2BGR)
            for cell in cells:
                x, y, rw, rh = cell['rect']
                inset = d['sample_inset']
                color = (0, 150, 0) if cell['bit'] is not None else (0, 0, 220)
                cv2.rectangle(overlay, (int(x + rw * inset), int(y + rh * inset)),
                              (int(x + rw * (1-inset)), int(y + rh * (1-inset))), color, 3)
                cv2.putText(overlay, str(cell['index']), (x, y - 8), cv2.FONT_HERSHEY_SIMPLEX, .7, color, 2)
            diagnostic = DecodeResult(not error, ''.join(bits) if not error else None, error,
                dict(contrast=round(contrast, 2), sharpness=round(sharpness, 2),
                     long_edge_px=round(float(edge_w), 1), short_edge_px=round(float(edge_h), 1),
                     orientation_quarter_turns=turn, pattern_version=c['version']), cells,
                source.astype(int).tolist(), {**result.images, 'warped': _jpeg(warp), 'overlay': _jpeg(overlay)})
            if not error:
                valid.append(diagnostic)
            elif best_stage < 1:
                result, best_stage = diagnostic, 1
    if len(valid) == 1:
        return valid[0]
    if len(valid) > 1:
        result = valid[0]
        result.ok, result.bits, result.error = False, None, '发现多个有效编码或方向不唯一，请只拍摄一个编码'
    return result

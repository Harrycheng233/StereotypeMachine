import io

import cv2
import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFilter

from backend.optical import pattern_config, render_pattern
from backend.vision import decode_photo


def jpeg(image):
    stream = io.BytesIO()
    image.save(stream, 'JPEG', quality=85)
    return stream.getvalue()


def camera_image(bits):
    pattern = render_pattern(bits)
    pattern.thumbnail((310, 220), Image.Resampling.LANCZOS)
    image = Image.new('RGB', (320, 240), 'white')
    image.paste(pattern, ((320 - pattern.width) // 2, (240 - pattern.height) // 2))
    return image


def test_all_256_patterns_at_camera_resolution():
    for value in range(256):
        bits = f'{value:08b}'
        result = decode_photo(jpeg(camera_image(bits)))
        assert result.ok and result.bits == bits, (bits, result.public())


@pytest.mark.parametrize('degrees', [0, 90, 180, 270, 7, -7])
@pytest.mark.parametrize('bits', ['00000000', '11111111', '10000001', '01011010'])
def test_rotations(bits, degrees):
    image = camera_image(bits).rotate(degrees, expand=True, fillcolor='white')
    result = decode_photo(jpeg(image))
    assert result.ok and result.bits == bits, result.public()


def test_perspective_and_moderate_exposure_noise():
    image = np.array(camera_image('10110010'))
    source = np.float32([[0, 0], [319, 0], [319, 239], [0, 239]])
    target = np.float32([[12, 12], [310, 0], [302, 228], [0, 239]])
    warped = cv2.warpPerspective(image, cv2.getPerspectiveTransform(source, target), (320, 240), borderValue=(255,255,255))
    rng = np.random.default_rng(7)
    exposed = np.clip(warped.astype(float) * .65 + 25 + rng.normal(0, 2, warped.shape), 0, 255).astype('uint8')
    result = decode_photo(jpeg(Image.fromarray(exposed)))
    assert result.ok and result.bits == '10110010', result.public()


@pytest.mark.parametrize('kind', ['blank', 'dark', 'cropped', 'blur', 'gray_cell', 'striped_cell', 'missing_marker', 'low_contrast', 'too_small', 'multiple'])
def test_unreliable_images_never_return_bits(kind):
    image = camera_image('10110010')
    if kind in {'blank', 'dark'}:
        image = Image.new('RGB', (320, 240), 'white' if kind == 'blank' else 'black')
    elif kind == 'cropped':
        image = image.crop((60, 30, 290, 200))
    elif kind == 'blur':
        image = image.filter(ImageFilter.GaussianBlur(7))
    elif kind in {'gray_cell', 'striped_cell', 'missing_marker'}:
        image = render_pattern('10110010')
        q = pattern_config()['quiet_zone']
        draw = ImageDraw.Draw(image)
        if kind == 'gray_cell':
            draw.rectangle((q+60, q+132, q+143, q+227), fill=(128,128,128))
        elif kind == 'striped_cell':
            draw.rectangle((q+60, q+132, q+102, q+227), fill='white')
        else:
            draw.rectangle((q+60, q+48, q+107, q+95), fill='white')
        image.thumbnail((310, 220), Image.Resampling.LANCZOS)
    elif kind == 'low_contrast':
        image = Image.fromarray((np.array(image).astype(float) * .15 + 100).astype('uint8'))
    elif kind == 'too_small':
        image = image.resize((120, 90))
    elif kind == 'multiple':
        image = Image.new('RGB', (640, 240), 'white')
        image.paste(camera_image('10110010'), (0,0))
        image.paste(camera_image('00000000'), (320,0))
    result = decode_photo(jpeg(image))
    assert not result.ok and result.bits is None, result.public()


def test_invalid_image():
    assert not decode_photo(b'not a jpeg').ok
    assert not decode_photo(b'').ok

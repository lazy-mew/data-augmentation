import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageEnhance, ImageFilter, ImageOps

from .base import Augmenter, Param, register


def load_image(path) -> Image.Image:
    img = Image.open(path)
    img = ImageOps.exif_transpose(img)
    if img.mode not in ("RGB", "RGBA", "L"):
        has_alpha = "A" in img.mode or "transparency" in img.info
        img = img.convert("RGBA" if has_alpha else "RGB")
    img.load()
    return img


def save_image(img: Image.Image, base: Path, orig_ext: str) -> Path:
    """Lưu ảnh: PNG nếu gốc là PNG hoặc có alpha, còn lại JPEG. Trả về đường dẫn đã lưu."""
    if img.mode == "RGBA" or orig_ext.lower() == ".png":
        path = base.with_suffix(".png")
        img.save(path, format="PNG")
    else:
        path = base.with_suffix(".jpg")
        img.save(path, format="JPEG", quality=95)
    return path


def _rgb(img: Image.Image, fn) -> Image.Image:
    """Áp dụng fn lên kênh màu, giữ nguyên kênh alpha."""
    if img.mode == "RGBA":
        out = fn(img.convert("RGB")).convert("RGB")
        out.putalpha(img.getchannel("A"))
        return out
    return fn(img)


@register
class FlipH(Augmenter):
    name, label, media = "flip_h", "Lật ngang", "image"
    description = "Lật ảnh theo chiều ngang (gương)."

    def apply(self, img, p, rng):
        return ImageOps.mirror(img)


@register
class FlipV(Augmenter):
    name, label, media = "flip_v", "Lật dọc", "image"
    description = "Lật ảnh theo chiều dọc."

    def apply(self, img, p, rng):
        return ImageOps.flip(img)


@register
class Rotate(Augmenter):
    name, label, media = "rotate", "Xoay", "image"
    description = "Xoay ngẫu nhiên trong khoảng [-góc, +góc]."
    params = [Param("max_angle", "Góc tối đa (độ)", "float", 30, 1, 180, 1),
              Param("expand", "Mở rộng khung để không mất góc", "bool", False)]

    def apply(self, img, p, rng):
        angle = rng.uniform(-p["max_angle"], p["max_angle"])
        return img.rotate(angle, resample=Image.BICUBIC, expand=p["expand"])


@register
class RandomCrop(Augmenter):
    name, label, media = "random_crop", "Cắt ngẫu nhiên", "image"
    description = "Cắt một vùng ngẫu nhiên rồi (tuỳ chọn) phóng lại về kích thước gốc."
    params = [Param("min_scale", "Tỉ lệ cạnh tối thiểu", "float", 0.6, 0.1, 1.0, 0.05),
              Param("keep_size", "Phóng về kích thước gốc", "bool", True)]

    def apply(self, img, p, rng):
        w, h = img.size
        s = rng.uniform(p["min_scale"], 1.0)
        cw, ch = max(1, int(w * s)), max(1, int(h * s))
        x, y = rng.randint(0, w - cw), rng.randint(0, h - ch)
        out = img.crop((x, y, x + cw, y + ch))
        return out.resize((w, h), Image.BICUBIC) if p["keep_size"] else out


@register
class Resize(Augmenter):
    name, label, media = "resize", "Đổi kích thước", "image"
    description = "Co/giãn ảnh theo hệ số ngẫu nhiên trong khoảng chọn."
    params = [Param("scale_min", "Hệ số nhỏ nhất", "float", 0.5, 0.1, 3.0, 0.05),
              Param("scale_max", "Hệ số lớn nhất", "float", 1.5, 0.1, 3.0, 0.05)]

    def apply(self, img, p, rng):
        lo, hi = sorted((p["scale_min"], p["scale_max"]))
        f = rng.uniform(lo, hi)
        w, h = img.size
        return img.resize((max(8, int(w * f)), max(8, int(h * f))), Image.BICUBIC)


@register
class Brightness(Augmenter):
    name, label, media = "brightness", "Độ sáng", "image"
    description = "Tăng/giảm độ sáng ngẫu nhiên."
    params = [Param("delta", "Biên độ thay đổi", "float", 0.4, 0.05, 0.95, 0.05)]

    def apply(self, img, p, rng):
        f = rng.uniform(1 - p["delta"], 1 + p["delta"])
        return _rgb(img, lambda im: ImageEnhance.Brightness(im).enhance(f))


@register
class Contrast(Augmenter):
    name, label, media = "contrast", "Độ tương phản", "image"
    description = "Tăng/giảm tương phản ngẫu nhiên."
    params = [Param("delta", "Biên độ thay đổi", "float", 0.4, 0.05, 0.95, 0.05)]

    def apply(self, img, p, rng):
        f = rng.uniform(1 - p["delta"], 1 + p["delta"])
        return _rgb(img, lambda im: ImageEnhance.Contrast(im).enhance(f))


@register
class Blur(Augmenter):
    name, label, media = "blur", "Làm mờ (Gaussian)", "image"
    description = "Làm mờ Gaussian với bán kính ngẫu nhiên."
    params = [Param("max_radius", "Bán kính tối đa", "float", 2.0, 0.2, 10, 0.2)]

    def apply(self, img, p, rng):
        return img.filter(ImageFilter.GaussianBlur(rng.uniform(0.1, p["max_radius"])))


@register
class GaussianNoise(Augmenter):
    name, label, media = "gaussian_noise", "Nhiễu Gaussian", "image"
    description = "Cộng nhiễu Gaussian lên từng điểm ảnh."
    params = [Param("sigma", "Độ lệch chuẩn (0-255)", "float", 20, 1, 100, 1)]

    def apply(self, img, p, rng):
        def f(im):
            arr = np.asarray(im).astype(np.float32)
            g = np.random.default_rng(rng.getrandbits(32))
            arr += g.normal(0, p["sigma"] * rng.uniform(0.5, 1.0), arr.shape)
            return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
        return _rgb(img, f)


@register
class HsvShift(Augmenter):
    name, label, media = "hsv_shift", "Đổi màu (HSV)", "image"
    description = "Dịch sắc độ, độ bão hoà và giá trị sáng."
    params = [Param("hue", "Dịch sắc độ tối đa (độ)", "float", 20, 0, 180, 1),
              Param("saturation", "Biên độ bão hoà", "float", 0.3, 0, 0.95, 0.05),
              Param("value", "Biên độ giá trị sáng", "float", 0.3, 0, 0.95, 0.05)]

    def apply(self, img, p, rng):
        def f(im):
            if im.mode != "RGB":
                im = im.convert("RGB")
            hsv = np.asarray(im.convert("HSV")).astype(np.float32)
            hsv[..., 0] = (hsv[..., 0] + rng.uniform(-p["hue"], p["hue"]) * 255 / 360) % 256
            hsv[..., 1] *= 1 + rng.uniform(-p["saturation"], p["saturation"])
            hsv[..., 2] *= 1 + rng.uniform(-p["value"], p["value"])
            hsv = np.clip(hsv, 0, 255).astype(np.uint8)
            chans = [Image.fromarray(hsv[..., i]) for i in range(3)]
            return Image.merge("HSV", chans).convert("RGB")
        return _rgb(img, f)


@register
class Grayscale(Augmenter):
    name, label, media = "grayscale", "Ảnh xám", "image"
    description = "Chuyển sang thang xám (giữ 3 kênh)."

    def apply(self, img, p, rng):
        return _rgb(img, lambda im: im.convert("L").convert("RGB"))

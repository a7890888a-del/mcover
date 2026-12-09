"""三款「先画底图、再贴素材」的封面：霓虹、胶片、构成。

底图全部由 PIL/numpy 现场画出来，不依赖媒体库的背景图；媒体图只作为画框里的内容。
"""
import math

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

from mcover.style.covers import (
    Cover, GHOST_WHITE, INK, SILVER,
    border_layer, composite_at, rounded_mask, shadow_layer, slid, with_alpha,
)


def _gradient(size, top, bottom):
    width, height = size
    ramp = np.linspace(0.0, 1.0, height, dtype=np.float32)[:, None, None]
    top_color = np.array(top, dtype=np.float32)[None, None, :]
    bottom_color = np.array(bottom, dtype=np.float32)[None, None, :]
    array = top_color * (1.0 - ramp) + bottom_color * ramp
    array = np.repeat(array, width, axis=1)
    return Image.fromarray(np.clip(array, 0, 255).astype(np.uint8), "RGB")


def _paper(size, color=(238, 231, 214), noise=6.0):
    width, height = size
    rng = np.random.default_rng(7)
    base = np.full((height, width, 3), color, dtype=np.float32)
    base += rng.normal(0.0, noise, (height, width, 1))
    return Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), "RGB")


def _scanlines(size, alpha=16, step=3, offset=0):
    width, height = size
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    for y in range(0, height, max(1, step)):
        line_y = (y + int(offset)) % height
        draw.line([(0, line_y), (width, line_y)], fill=(0, 0, 0, alpha))
    return layer


def _glow(size, center, radius, color, alpha):
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    for scale, strength in ((1.0, 1.0), (0.72, 0.8), (0.45, 0.65)):
        r = max(1, int(radius * scale))
        draw.ellipse([center[0] - r, center[1] - r, center[0] + r, center[1] + r],
                     fill=tuple(color) + (int(alpha * strength),))
    return layer.filter(ImageFilter.GaussianBlur(max(2.0, radius * 0.28)))


def _card(cover, index, size, radius, border=None, border_width=0):
    image = cover.fit(index, size).convert("RGBA")
    mask = rounded_mask(size, radius)
    card = Image.new("RGBA", size, (0, 0, 0, 0))
    card.paste(image, (0, 0), mask)
    if border:
        card.alpha_composite(border_layer(size, radius, border, border_width))
    return card


class Neon(Cover):
    """霓虹：深色地面网格 + 发光圆斑，左边大图、右边三张海报。"""

    def prepare(self):
        width, height, s = self.W, self.H, self.s
        accent = tuple(self.accent or (88, 221, 163))
        base = _gradient(self.size, (7, 9, 22), (28, 10, 38)).convert("RGBA")

        draw = ImageDraw.Draw(base)
        horizon = int(height * 0.64)
        vanish_x = int(width * 0.52)
        for index in range(-10, 11):
            x = int(vanish_x + index * width * 0.09)
            draw.line([(x, height), (vanish_x, horizon)], fill=(60, 240, 200, 22),
                      width=max(1, int(2 * s)))
        for index in range(1, 10):
            y = int(horizon + (height - horizon) * (index / 9.0) ** 1.7)
            draw.line([(0, y), (width, y)], fill=(60, 240, 200, 18),
                      width=max(1, int(1 * s)))
        draw.line([(0, horizon), (width, horizon)], fill=accent + (150,), width=max(2, int(3 * s)))

        base.alpha_composite(_glow(self.size, (int(width * 0.18), int(height * 0.20)),
                                   int(width * 0.24), accent, int(70 * self.ratio)))
        base.alpha_composite(_glow(self.size, (int(width * 0.84), int(height * 0.30)),
                                   int(width * 0.20), (255, 70, 160), int(42 * self.ratio)))
        base.alpha_composite(_scanlines(self.size, 16, max(2, int(3 * s))))

        hero_size = (int(width * 0.56), int(height * 0.55))
        hero_at = (int(width * 0.055), int(height * 0.085))
        base.alpha_composite(shadow_layer(self.size, (hero_at[0], hero_at[1],
                                                       hero_at[0] + hero_size[0], hero_at[1] + hero_size[1]),
                                          int(20 * s), int(26 * s), 0.62, int(10 * s)))
        base.alpha_composite(_card(self, 0, hero_size, int(20 * s), accent + (235,), max(2, int(3 * s))),
                             hero_at)

        thumb_size = (int(width * 0.105), int(height * 0.185))
        thumb_x, thumb_y = int(width * 0.68), int(height * 0.10)
        gap = int(height * 0.035)
        for index in range(3):
            card = _card(self, index + 1, thumb_size, int(10 * s), (255, 255, 255, 75), max(1, int(2 * s)))
            base.alpha_composite(card, (thumb_x, thumb_y + index * (thumb_size[1] + gap)))

        block, margin, _ink = self.title_block(width * 0.55, sub_style="tag",
                                               shadow=self.text_shadow(160))
        base.alpha_composite(block, (int(width * 0.055) - margin, int(height * 0.69) - margin))
        draw = ImageDraw.Draw(base)
        draw.line([(int(width * 0.06), int(height * 0.685)),
                   (int(width * 0.06) + int(width * 0.18), int(height * 0.685))],
                  fill=accent + (230,), width=max(2, int(4 * s)))
        self._base = base
        self._accent = accent
        self._glow_layer = _glow(self.size, (int(width * 0.18), int(height * 0.20)),
                                 int(width * 0.24), accent, 70)
        self._static = base.convert("RGB")

    def frame(self, phase):
        if not self.animated:
            return self._static
        image = self._base.copy()
        pulse = 0.25 + 0.40 * (0.5 + 0.5 * math.sin(phase * math.tau))
        image = Image.alpha_composite(image, with_alpha(self._glow_layer, pulse))
        # 一道霓虹扫描光从上往下走
        beam = Image.new("RGBA", self.size, (0, 0, 0, 0))
        draw = ImageDraw.Draw(beam)
        y = int((phase % 1.0) * (self.H + 80)) - 40
        thickness = max(2, int(3 * self.s))
        draw.rectangle([0, y - thickness, self.W, y + thickness], fill=self._accent + (150,))
        beam = beam.filter(ImageFilter.GaussianBlur(max(2.0, 7 * self.s)))
        image = Image.alpha_composite(image, beam)
        image = Image.alpha_composite(image, _scanlines(self.size, 14, max(2, int(3 * self.s)),
                                                        offset=int(phase * self.H)))
        return image.convert("RGB")


class Film(Cover):
    """胶片：米色纸底，黑色胶片框和齿孔，两张小拍立得，红色标记。"""

    def prepare(self):
        width, height, s = self.W, self.H, self.s
        accent = tuple(self.accent or (190, 55, 45))
        base = _paper(self.size).convert("RGBA")
        draw = ImageDraw.Draw(base)

        strip = (int(width * 0.04), int(height * 0.06), int(width * 0.66), int(height * 0.68))
        draw.rounded_rectangle(strip, radius=int(10 * s), fill=(18, 17, 16, 255))
        hole_w, hole_h = int(width * 0.012), int(height * 0.026)
        hole_gap = int(width * 0.022)
        for x in range(strip[0] + hole_gap, strip[2] - hole_w, hole_gap + hole_w):
            for y in (strip[1] + int(height * 0.014), strip[3] - hole_h - int(height * 0.014)):
                draw.rounded_rectangle([x, y, x + hole_w, y + hole_h], radius=int(3 * s),
                                       fill=(238, 231, 214, 230))
        draw.rectangle([strip[0], strip[3] - int(height * 0.012), strip[2],
                        strip[3] - int(height * 0.004)], fill=accent + (255,))

        pad = int(width * 0.035)
        hero_size = (strip[2] - strip[0] - pad * 2, strip[3] - strip[1] - pad * 2)
        hero_at = (strip[0] + pad, strip[1] + pad)
        base.alpha_composite(shadow_layer(self.size, (hero_at[0], hero_at[1],
                                                       hero_at[0] + hero_size[0], hero_at[1] + hero_size[1]),
                                          int(4 * s), int(20 * s), 0.45, int(8 * s)))
        base.alpha_composite(_card(self, 0, hero_size, int(4 * s), (245, 240, 228, 220), max(1, int(2 * s))),
                             hero_at)

        small_size = (int(width * 0.275), int(height * 0.235))
        small_x = int(width * 0.70)
        for index, small_y in ((1, int(height * 0.10)), (2, int(height * 0.40))):
            base.alpha_composite(shadow_layer(self.size, (small_x, small_y, small_x + small_size[0],
                                                           small_y + small_size[1]),
                                              int(6 * s), int(16 * s), 0.4, int(6 * s)))
            base.alpha_composite(_card(self, index, small_size, int(5 * s), (255, 255, 255, 230),
                                       max(1, int(2 * s))), (small_x, small_y))

        block, margin, _ink = self.title_block(width * 0.55, sub_style="tag",
                                               main_fill=INK, sub_fill=INK, shadow=None)
        base.alpha_composite(block, (int(width * 0.06) - margin, int(height * 0.70) - margin))
        draw = ImageDraw.Draw(base)
        draw.line([(int(width * 0.07), int(height * 0.695)),
                   (int(width * 0.07) + int(width * 0.12), int(height * 0.695))],
                  fill=accent + (240,), width=max(2, int(4 * s)))
        self._base = base
        self._static = base.convert("RGB")

    def frame(self, phase):
        if not self.animated:
            return self._static
        zoom = 1.03
        pan_x = math.sin(phase * math.tau) * 0.025
        pan_y = math.cos(phase * math.tau) * 0.010
        image = slid(self._base.convert("RGB"), zoom=zoom, pan_x=pan_x, pan_y=pan_y)
        factor = 1.0 + 0.02 * math.sin(phase * math.tau * 6)
        return ImageEnhance.Brightness(image).enhance(factor)


class Geometric(Cover):
    """构成：米色纸底上的几何色块，左边大标题，底部一排海报。"""

    def prepare(self):
        width, height, s = self.W, self.H, self.s
        accent = tuple(self.accent or (88, 221, 163))
        base = _paper(self.size, (242, 238, 228), 5).convert("RGBA")
        draw = ImageDraw.Draw(base)

        draw.ellipse([int(width * 0.52), -int(height * 0.12),
                      int(width * 1.12), int(height * 0.55)], fill=accent + (255,))
        draw.polygon([(0, int(height * 0.72)), (width, int(height * 0.30)),
                      (width, int(height * 0.52)), (0, int(height * 0.94))], fill=(20, 20, 20, 255))
        draw.line([(int(width * 0.06), int(height * 0.10)), (int(width * 0.94), int(height * 0.10))],
                  fill=(20, 20, 20, 120), width=max(1, int(2 * s)))
        for index in range(6):
            x = int(width * (0.08 + index * 0.035))
            draw.ellipse([x, int(height * 0.115), x + int(5 * s), int(height * 0.115) + int(5 * s)],
                         fill=(20, 20, 20, 180))

        block, margin, _ink = self.title_block(width * 0.44, sub_style="tag",
                                               main_fill=INK, sub_fill=INK, shadow=None)
        base.alpha_composite(block, (int(width * 0.06) - margin, int(height * 0.18) - margin))

        poster_size = (int(width * 0.125), int(height * 0.245))
        start_x = int(width * 0.36)
        gap = int(width * 0.012)
        poster_y = int(height * 0.685)
        for index in range(4):
            x = start_x + index * (poster_size[0] + gap)
            base.alpha_composite(shadow_layer(self.size, (x, poster_y, x + poster_size[0],
                                                           poster_y + poster_size[1]),
                                              int(8 * s), int(14 * s), 0.35, int(7 * s)))
            base.alpha_composite(_card(self, index, poster_size, int(6 * s), (255, 255, 255, 235),
                                       max(1, int(2 * s))), (x, poster_y))
        self._base = base
        self._static = base.convert("RGB")

    def frame(self, phase):
        if not self.animated:
            return self._static
        zoom = 1.03
        pan_x = math.sin(phase * math.tau) * 0.030
        pan_y = math.cos(phase * math.tau) * 0.008
        return slid(self._base.convert("RGB"), zoom=zoom, pan_x=pan_x, pan_y=pan_y)


DESIGN_COVERS = {13: Neon, 14: Film, 15: Geometric}

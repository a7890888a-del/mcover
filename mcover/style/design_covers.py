"""三款「静态底图 + 海报交替替换」的封面：霓虹、胶片、构成。

底图和文字全部静止，动效只发生在海报格子里：一张滑出、下一张滑入，
像轮播一样交替，整幅画面不晃。
"""
import math

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from mcover.style.covers import (
    Cover, INK,
    border_layer, rounded_mask, shadow_layer, beats, ease_in_out,
)


# ---------------------------------------------------------------- 绘制工具


def _gradient(size, top, bottom):
    width, height = size
    ramp = np.linspace(0.0, 1.0, height, dtype=np.float32)[:, None, None]
    top_color = np.array(top, dtype=np.float32)[None, None, :]
    bottom_color = np.array(bottom, dtype=np.float32)[None, None, :]
    array = top_color * (1.0 - ramp) + bottom_color * ramp
    array = np.repeat(array, width, axis=1)
    return Image.fromarray(np.clip(array, 0, 255).astype(np.uint8), "RGB")


def _paper(size, color=(241, 235, 222), noise=4.0):
    width, height = size
    rng = np.random.default_rng(23)
    base = np.full((height, width, 3), color, dtype=np.float32)
    base += rng.normal(0.0, noise, (height, width, 1))
    return Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), "RGB")


def _glow(size, center, radius, color, alpha):
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    for scale, strength in ((1.0, 1.0), (0.66, 0.7)):
        r = max(1, int(radius * scale))
        draw.ellipse([center[0] - r, center[1] - r, center[0] + r, center[1] + r],
                     fill=tuple(color) + (int(alpha * strength),))
    return layer.filter(ImageFilter.GaussianBlur(max(2.0, radius * 0.32)))


def _card(cover, index, size, radius, border=None, border_width=0):
    image = cover.fit(index, size).convert("RGBA")
    card = Image.new("RGBA", size, (0, 0, 0, 0))
    card.paste(image, (0, 0), rounded_mask(size, radius))
    if border:
        card.alpha_composite(border_layer(size, radius, border, border_width))
    return card


def _plate(size, radius, fill, border=None, border_width=0):
    plate = Image.new("RGBA", size, (0, 0, 0, 0))
    plate.paste(fill + (255,), (0, 0), rounded_mask(size, radius))
    if border:
        plate.alpha_composite(border_layer(size, radius, border, border_width))
    return plate


def _swap(canvas, cards, box, radius, progress, current, following, axis="x"):
    """把格子里的 current 换成 following：横向滑入或纵向滑入，边上裁齐。"""
    width, height = box[2] - box[0], box[3] - box[1]
    layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    first, second = cards[current], cards[following]
    if axis == "x":
        offset = int(round(-progress * width))
        layer.paste(first, (offset, 0), first)
        layer.paste(second, (offset + width, 0), second)
    else:
        offset = int(round(-progress * height))
        layer.paste(first, (0, offset), first)
        layer.paste(second, (0, offset + height), second)
    cut = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    cut.paste(layer, (0, 0), rounded_mask((width, height), radius))
    canvas.alpha_composite(cut, (box[0], box[1]))


# ---------------------------------------------------------------- 风格 13：霓虹


class Neon(Cover):
    """右侧一列海报向上轮换，左边大图横向替换；深色霓虹地面只做背景。"""

    def prepare(self):
        width, height, s = self.W, self.H, self.s
        self.accent = tuple(self.accent or (86, 226, 178))
        base = _gradient(self.size, (7, 9, 22), (24, 11, 34)).convert("RGBA")

        # 只在下三分之一画透视地面，上面保持干净
        draw = ImageDraw.Draw(base)
        horizon = int(height * 0.80)
        vanish = int(width * 0.34)
        for index in range(-14, 15):
            x = int(vanish + index * width * 0.062)
            draw.line([(x, height), (vanish, horizon)], fill=(70, 240, 205, 30),
                      width=max(1, int(2 * s)))
        for index in range(1, 7):
            y = int(horizon + (height - horizon) * (index / 6.0) ** 1.9)
            draw.line([(0, y), (width, y)], fill=(70, 240, 205, 22),
                      width=max(1, int(1 * s)))
        draw.line([(0, horizon), (width, horizon)], fill=self.accent + (110,),
                  width=max(1, int(2 * s)))

        base.alpha_composite(_glow(self.size, (int(width * 0.10), int(height * 0.14)),
                                   int(width * 0.22), self.accent, int(52 * self.ratio)))
        base.alpha_composite(_glow(self.size, (int(width * 0.88), int(height * 0.18)),
                                   int(width * 0.16), (255, 72, 158), int(30 * self.ratio)))

        margin = int(width * 0.06)
        block, block_margin, _ink = self.title_block(width * 0.52, sub_style="tag",
                                                     shadow=self.text_shadow(150))
        base.alpha_composite(block, (margin - block_margin, int(height * 0.055) - block_margin))
        draw = ImageDraw.Draw(base)
        bar_y = int(height * 0.048)
        draw.line([(margin, bar_y), (margin + int(width * 0.075), bar_y)],
                  fill=self.accent + (235,), width=max(2, int(4 * s)))

        self.hero_box = (margin, int(height * 0.245), margin + int(width * 0.52),
                         int(height * 0.245) + int(height * 0.55))
        hero_size = (self.hero_box[2] - self.hero_box[0], self.hero_box[3] - self.hero_box[1])
        self.hero_radius = int(16 * s)
        base.alpha_composite(shadow_layer(self.size, self.hero_box, self.hero_radius,
                                          int(22 * s), 0.60, int(10 * s)))
        base.alpha_composite(_plate(hero_size, self.hero_radius, (9, 11, 19),
                                    self.accent + (220,), max(1, int(2 * s))),
                             (self.hero_box[0], self.hero_box[1]))

        self.thumb_size = (int(width * 0.150), int(height * 0.200))
        self.thumb_x = int(width * 0.735)
        self.thumb_radius = int(9 * s)
        self.thumb_boxes = []
        for index in range(3):
            y = int(height * (0.105 + index * 0.255))
            box = (self.thumb_x, y, self.thumb_x + self.thumb_size[0], y + self.thumb_size[1])
            self.thumb_boxes.append(box)
            base.alpha_composite(shadow_layer(self.size, box, self.thumb_radius,
                                              int(10 * s), 0.55, int(4 * s)))
            base.alpha_composite(_plate(self.thumb_size, self.thumb_radius, (9, 11, 19),
                                        (255, 255, 255, 60), max(1, int(1 * s))),
                                 (box[0], box[1]))

        self.hero_cards = [_card(self, index, hero_size, self.hero_radius,
                                 self.accent + (210,), max(1, int(2 * s)))
                           for index in range(self.count)]
        self.thumb_cards = []
        for box in self.thumb_boxes:
            size = (box[2] - box[0], box[3] - box[1])
            self.thumb_cards.append([_card(self, index, size, self.thumb_radius,
                                           (255, 255, 255, 55), max(1, int(1 * s)))
                                     for index in range(self.count)])
        self._bg = base
        self._static = self._compose(0.0, animate=False)

    def _compose(self, phase, animate=True):
        canvas = self._bg.copy()
        current, following, progress = beats(phase, self.count, hold=0.66, curve=ease_in_out)
        if not animate:
            progress = 0.0
            following = current
        _swap(canvas, self.hero_cards, self.hero_box, self.hero_radius, progress,
              current, following, axis="x")
        for index, box in enumerate(self.thumb_boxes):
            if animate:
                local = (phase + index * 0.21) % 1.0
                cur, nxt, p = beats(local, self.count, hold=0.70, curve=ease_in_out)
            else:
                cur, nxt, p = (index + 1) % self.count, (index + 1) % self.count, 0.0
            _swap(canvas, self.thumb_cards[index], box, self.thumb_radius, p, cur, nxt, axis="y")
        return canvas

    def frame(self, phase):
        return self._static if not self.animated else self._compose(phase).convert("RGB")


# ---------------------------------------------------------------- 风格 14：胶片


class Film(Cover):
    """静止的胶片带里三格画面整体走片，换下一张。"""

    def prepare(self):
        width, height, s = self.W, self.H, self.s
        accent = tuple(self.accent or (188, 58, 46))
        base = _paper(self.size).convert("RGBA")
        draw = ImageDraw.Draw(base)

        band = (int(width * 0.055), int(height * 0.090), int(width * 0.945), int(height * 0.560))
        draw.rounded_rectangle(band, radius=int(10 * s), fill=(21, 20, 19, 255))
        draw.rounded_rectangle([band[0], band[3] - int(height * 0.010), band[2],
                                band[3] - int(height * 0.001)], radius=int(3 * s),
                               fill=accent + (255,))

        hole_w, hole_h = int(width * 0.012), int(height * 0.026)
        gap = int(width * 0.0125)
        for row_y in (band[1] + int(height * 0.009), band[3] - hole_h - int(height * 0.009)):
            x = band[0] + gap
            while x + hole_w < band[2] - gap:
                draw.rounded_rectangle([x, row_y, x + hole_w, row_y + hole_h],
                                       radius=int(3 * s), fill=(241, 235, 222, 240))
                x += hole_w + gap

        inset_x, inset_y = int(width * 0.030), int(height * 0.048)
        self.gate = (band[0] + inset_x, band[1] + inset_y, band[2] - inset_x, band[3] - inset_y)
        self.slots = 3
        self.slot_gap = int(width * 0.010)
        slot_w = (self.gate[2] - self.gate[0] - self.slot_gap * (self.slots - 1)) // self.slots
        self.slot_w = slot_w
        self.slot_h = self.gate[3] - self.gate[1]
        self.slot_radius = max(2, int(2 * s))

        block, block_margin, _ink = self.title_block(width * 0.50, sub_style="tag",
                                                     main_fill=INK, sub_fill=INK, shadow=None)
        base.alpha_composite(block, (int(width * 0.06) - block_margin,
                                     int(height * 0.655) - block_margin))
        draw = ImageDraw.Draw(base)
        bar_y = int(height * 0.635)
        draw.line([(int(width * 0.062), bar_y), (int(width * 0.062) + int(width * 0.085), bar_y)],
                  fill=accent + (235,), width=max(2, int(4 * s)))
        label_font = ImageFont.load_default(size=max(10, int(15 * s)))
        draw.text((int(width * 0.94), int(height * 0.70)), "35MM · CINEMA", font=label_font,
                  fill=(28, 26, 24, 130), anchor="ra")

        self.cards = [_card(self, index, (slot_w, self.slot_h), self.slot_radius,
                            (250, 246, 236, 150), max(1, int(1 * s)))
                      for index in range(self.count)]
        self._bg = base
        self._static = self._compose(0.0, animate=False)

    def _compose(self, phase, animate=True):
        canvas = self._bg.copy()
        current, following, progress = beats(phase, self.count, hold=0.62, curve=ease_in_out)
        if not animate:
            progress = 0.0
        step = self.slot_w + self.slot_gap
        layer = Image.new("RGBA", (self.gate[2] - self.gate[0], self.gate[3] - self.gate[1]),
                          (0, 0, 0, 0))
        for slot in range(self.slots + 1):
            index = (current + slot) % self.count
            x = int(round(slot * step - progress * step))
            layer.paste(self.cards[index], (x, 0), self.cards[index])
        canvas.alpha_composite(layer, (self.gate[0], self.gate[1]))
        return canvas

    def frame(self, phase):
        return self._static if not self.animated else self._compose(phase).convert("RGB")


# ---------------------------------------------------------------- 风格 15：构成


class Geometric(Cover):
    """右侧 2×2 海报墙，四格错开时间纵向擦换；左侧是几何色块和标题。"""

    def prepare(self):
        width, height, s = self.W, self.H, self.s
        accent = tuple(self.accent or (88, 221, 163))
        base = _paper(self.size, (243, 239, 229), 3.5).convert("RGBA")
        draw = ImageDraw.Draw(base)

        draw.ellipse([int(width * 0.62), -int(height * 0.18),
                      int(width * 1.10), int(height * 0.44)], fill=accent + (255,))
        draw.polygon([(0, int(height * 0.90)), (width, int(height * 0.55)),
                      (width, int(height * 0.66)), (0, int(height * 1.01))],
                     fill=(18, 18, 18, 255))
        draw.line([(int(width * 0.06), int(height * 0.088)), (int(width * 0.46), int(height * 0.088))],
                  fill=(20, 20, 20, 150), width=max(1, int(2 * s)))
        for index in range(7):
            x = int(width * (0.06 + index * 0.013))
            draw.ellipse([x, int(height * 0.101), x + int(4 * s), int(height * 0.101) + int(4 * s)],
                         fill=(20, 20, 20, 190))

        block, block_margin, _ink = self.title_block(width * 0.42, sub_style="tag",
                                                     main_fill=INK, sub_fill=INK, shadow=None)
        base.alpha_composite(block, (int(width * 0.07) - block_margin,
                                     int(height * 0.125) - block_margin))

        poster_h = int(height * 0.335)
        poster_w = int(poster_h * 0.72)
        gap = int(width * 0.020)
        self.radius = int(6 * s)
        self.boxes, self.cards = [], []
        start_x = int(width * 0.06)
        for index in range(4):
            x = start_x + index * (poster_w + gap)
            y = int(height * 0.545) + (int(height * 0.030) if index % 2 else 0)
            box = (x, y, x + poster_w, y + poster_h)
            self.boxes.append(box)
            base.alpha_composite(shadow_layer(self.size, box, self.radius, int(14 * s),
                                              0.40, int(8 * s)))
            base.alpha_composite(_plate((poster_w, poster_h), self.radius, (250, 248, 242),
                                        (255, 255, 255, 200), max(1, int(2 * s))), (x, y))
            self.cards.append([_card(self, i, (poster_w, poster_h), self.radius,
                                     (255, 255, 255, 225), max(1, int(2 * s)))
                               for i in range(self.count)])

        number_font = ImageFont.load_default(size=max(10, int(15 * s)))
        self._badges = []
        for index, box in enumerate(self.boxes):
            badge = Image.new("RGBA", (int(width * 0.036), int(height * 0.040)), accent + (235,))
            ImageDraw.Draw(badge).text((badge.width / 2, badge.height / 2), f"0{index + 1}",
                                       font=number_font, fill=INK + (255,), anchor="mm")
            self._badges.append(badge)
        self._bg = base
        self._static = self._compose(0.0, animate=False)

    def _compose(self, phase, animate=True):
        canvas = self._bg.copy()
        for index, box in enumerate(self.boxes):
            if animate:
                local = (phase + index * 0.19) % 1.0
                cur, nxt, progress = beats(local, self.count, hold=0.68, curve=ease_in_out)
            else:
                cur, nxt, progress = index % self.count, index % self.count, 0.0
            _swap(canvas, self.cards[index], box, self.radius, progress, cur, nxt, axis="y")
            canvas.alpha_composite(self._badges[index], (box[0] + int(6 * self.s),
                                                         box[1] + int(6 * self.s)))
        return canvas

    def frame(self, phase):
        return self._static if not self.animated else self._compose(phase).convert("RGB")


DESIGN_COVERS = {13: Neon, 14: Film, 15: Geometric}

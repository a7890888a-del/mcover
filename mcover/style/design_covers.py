"""三款「静态底图 + 海报交替替换」的封面：霓虹、胶片、构成。

底图和文字全部静止，动效只发生在海报格子里：一张滑出、下一张滑入，
像轮播一样交替，整幅画面不晃。
"""
import math

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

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


# ---------------------------------------------------------------- 风格 16：极简


class Minimal(Cover):
    """白纸、细线、一大张海报；换图时海报在框里缓缓滑上。"""

    def prepare(self):
        width, height, s = self.W, self.H, self.s
        base = _paper(self.size, (250, 249, 246), 2.5).convert("RGBA")
        draw = ImageDraw.Draw(base)

        draw.line([(int(width * 0.06), int(height * 0.075)), (int(width * 0.94), int(height * 0.075))],
                  fill=(20, 20, 20, 190), width=max(1, int(2 * s)))
        small = ImageFont.load_default(size=max(10, int(14 * s)))
        draw.text((int(width * 0.94), int(height * 0.038)), "MCOVER · COLLECTION",
                  font=small, fill=(30, 30, 30, 120), anchor="ra")

        block, block_margin, _ink = self.title_block(width * 0.34, sub_style="tag",
                                                     main_fill=INK, sub_fill=INK, shadow=None)
        base.alpha_composite(block, (int(width * 0.06) - block_margin,
                                     int(height * 0.115) - block_margin))

        poster_h = int(height * 0.66)
        poster_w = int(poster_h * 0.72)
        self.box = (int(width * 0.06), int(height * 0.245),
                    int(width * 0.06) + poster_w, int(height * 0.245) + poster_h)
        self.radius = max(2, int(2 * s))
        base.alpha_composite(shadow_layer(self.size, self.box, self.radius, int(18 * s), 0.16,
                                          int(8 * s)))
        base.alpha_composite(_plate((poster_w, poster_h), self.radius, (240, 239, 235),
                                    (20, 20, 20, 40), max(1, int(1 * s))), (self.box[0], self.box[1]))

        draw.line([(self.box[2] + int(width * 0.05), int(height * 0.245)),
                   (self.box[2] + int(width * 0.05), int(height * 0.82))],
                  fill=(20, 20, 20, 60), width=max(1, int(1 * s)))
        caption_y = int(height * 0.62)
        for index, text in enumerate(("THREE WAYS TO WATCH", "A QUIET COVER SYSTEM")):
            draw.text((self.box[2] + int(width * 0.06), caption_y + index * int(height * 0.06)),
                      text, font=small, fill=(30, 30, 30, 110))
        draw.text((self.box[2] + int(width * 0.06), int(height * 0.86)), "01 / 03",
                  font=small, fill=(30, 30, 30, 90))

        self.cards = [_card(self, index, (poster_w, poster_h), self.radius,
                            None, 0) for index in range(self.count)]
        self._bg = base
        self._static = self._compose(0.0, animate=False)

    def _compose(self, phase, animate=True):
        canvas = self._bg.copy()
        current, following, progress = beats(phase, self.count, hold=0.70, curve=ease_in_out)
        if not animate:
            current, following, progress = 0, 0, 0.0
        _swap(canvas, self.cards, self.box, self.radius, progress, current, following, axis="y")
        return canvas

    def frame(self, phase):
        return self._static if not self.animated else self._compose(phase).convert("RGB")


# ---------------------------------------------------------------- 风格 17：杂志


class Magazine(Cover):
    """纸面排版：左侧大标题和期号，右边一张带白边的照片，照片里换图。"""

    def prepare(self):
        width, height, s = self.W, self.H, self.s
        accent = tuple(self.accent or (188, 58, 46))
        base = _paper(self.size, (246, 242, 234), 3.5).convert("RGBA")
        draw = ImageDraw.Draw(base)

        ghost_font = ImageFont.truetype(self.fonts[0], int(height * 0.20))
        draw.text((int(width * 0.045), int(height * 0.020)), "01", font=ghost_font,
                  fill=(20, 20, 20, 30))

        draw.line([(int(width * 0.06), int(height * 0.285)), (int(width * 0.46), int(height * 0.285))],
                  fill=(20, 20, 20, 200), width=max(1, int(2 * s)))
        block, block_margin, _ink = self.title_block(width * 0.36, sub_style="tag",
                                                     main_fill=INK, sub_fill=INK, shadow=None)
        base.alpha_composite(block, (int(width * 0.06) - block_margin,
                                     int(height * 0.325) - block_margin))
        draw.line([(int(width * 0.06), int(height * 0.72)), (int(width * 0.46), int(height * 0.72))],
                  fill=(20, 20, 20, 120), width=max(1, int(1 * s)))
        small = ImageFont.load_default(size=max(9, int(12 * s)))
        draw.text((int(width * 0.06), int(height * 0.755)), "ISSUE 12 · COVER STORY",
                  font=small, fill=(30, 30, 30, 120))

        photo_h = int(height * 0.76)
        photo_w = int(photo_h * 0.78)
        photo_x = int(width * 0.56)
        photo_y = int(height * 0.11)
        photo = (photo_x, photo_y, photo_x + photo_w, photo_y + photo_h)
        base.alpha_composite(shadow_layer(self.size, photo, int(4 * s), int(22 * s), 0.35,
                                          int(12 * s)))
        base.paste((252, 250, 244, 255), (photo[0], photo[1], photo[2], photo[3]))
        inset = int(width * 0.014)
        self.box = (photo[0] + inset, photo[1] + inset, photo[2] - inset, photo[3] - inset)
        inner = (self.box[2] - self.box[0], self.box[3] - self.box[1])
        self.radius = max(1, int(1 * s))
        base.alpha_composite(_plate(inner, self.radius, (235, 232, 225), None, 0),
                             (self.box[0], self.box[1]))
        draw = ImageDraw.Draw(base)
        draw.line([(int(width * 0.60), int(height * 0.735)), (int(width * 0.86), int(height * 0.735))],
                  fill=accent + (220,), width=max(1, int(3 * s)))

        self.cards = [_card(self, index, inner, self.radius, None, 0) for index in range(self.count)]
        self._bg = base
        self._static = self._compose(0.0, animate=False)

    def _compose(self, phase, animate=True):
        canvas = self._bg.copy()
        current, following, progress = beats(phase, self.count, hold=0.68, curve=ease_in_out)
        if not animate:
            current, following, progress = 0, 0, 0.0
        _swap(canvas, self.cards, self.box, self.radius, progress, current, following, axis="x")
        return canvas

    def frame(self, phase):
        return self._static if not self.animated else self._compose(phase).convert("RGB")


# ---------------------------------------------------------------- 风格 18：票根


class Ticket(Cover):
    """深色背景上一张米色票根：左侧海报，右侧片名、副标题和条码。"""

    def prepare(self):
        width, height, s = self.W, self.H, self.s
        accent = tuple(self.accent or (208, 168, 96))
        base = _gradient(self.size, (12, 14, 20), (24, 20, 26)).convert("RGBA")
        base.alpha_composite(_glow(self.size, (int(width * 0.5), int(height * 0.95)),
                                   int(width * 0.42), accent, int(26 * self.ratio)))

        ticket = (int(width * 0.075), int(height * 0.185), int(width * 0.925), int(height * 0.815))
        draw = ImageDraw.Draw(base)
        base.alpha_composite(shadow_layer(self.size, ticket, int(16 * s), int(26 * s), 0.55,
                                          int(10 * s)))
        draw.rounded_rectangle(ticket, radius=int(16 * s), fill=(243, 236, 220, 255))

        notch_r = int(height * 0.037)
        for notch_x in (ticket[0], ticket[2]):
            draw.ellipse([notch_x - notch_r, int(height * 0.5) - notch_r,
                          notch_x + notch_r, int(height * 0.5) + notch_r],
                         fill=(12, 14, 20, 255))
        split_x = int(width * 0.70)
        for y in range(ticket[1] + int(height * 0.02), ticket[3] - int(height * 0.02),
                       max(2, int(10 * s))):
            draw.line([(split_x, y), (split_x, y + int(height * 0.012))],
                      fill=(60, 52, 40, 130), width=max(1, int(1 * s)))

        poster_h = int(height * 0.50)
        poster_w = int(poster_h * 0.72)
        poster_x = ticket[0] + int(width * 0.028)
        poster_y = ticket[1] + int(height * 0.055)
        self.box = (poster_x, poster_y, poster_x + poster_w, poster_y + poster_h)
        self.radius = max(2, int(3 * s))
        base.alpha_composite(_plate((poster_w, poster_h), self.radius, (30, 26, 22), None, 0),
                             (self.box[0], self.box[1]))

        text_x = self.box[2] + int(width * 0.03)
        block, block_margin, _ink = self.title_block(width * 0.20, sub_style="text",
                                                     main_fill=INK, sub_fill=INK, shadow=None)
        top = poster_y + int(height * 0.02)
        base.alpha_composite(block, (text_x - block_margin, top - block_margin))

        small = ImageFont.load_default(size=max(9, int(12 * s)))
        draw.text((text_x, int(height * 0.70)), "ADMIT ONE · MCOVER", font=small,
                  fill=(60, 52, 40, 150))
        rng = np.random.default_rng(5)
        step = max(3, int(5 * s))
        bar_x = int(width * 0.735)
        bar_top, bar_bottom = int(height * 0.24), int(height * 0.36)
        for _ in range(18):
            bar_w = max(1, step // 2)
            draw.rectangle([bar_x, bar_top, bar_x + bar_w, bar_bottom],
                           fill=(30, 26, 22, 220))
            bar_x += step

        self.cards = [_card(self, index, (poster_w, poster_h), self.radius, None, 0)
                      for index in range(self.count)]
        self._bg = base
        self._static = self._compose(0.0, animate=False)

    def _compose(self, phase, animate=True):
        canvas = self._bg.copy()
        current, following, progress = beats(phase, self.count, hold=0.66, curve=ease_in_out)
        if not animate:
            current, following, progress = 0, 0, 0.0
        _swap(canvas, self.cards, self.box, self.radius, progress, current, following, axis="y")
        return canvas

    def frame(self, phase):
        return self._static if not self.animated else self._compose(phase).convert("RGB")


# ---------------------------------------------------------------- 风格 19：分屏


class Split(Cover):
    """左半纯色块放标题，右半整幅海报，换图时横向滑入。"""

    def prepare(self):
        width, height, s = self.W, self.H, self.s
        accent = tuple(self.accent or (240, 180, 70))
        base = Image.new("RGBA", self.size, (250, 248, 243, 255))
        draw = ImageDraw.Draw(base)

        split = int(width * 0.44)
        draw.rectangle([0, 0, split, height], fill=accent + (255,))
        draw.rectangle([split, 0, width, height], fill=(18, 18, 20, 255))
        self.box = (split, 0, width, height)
        self.radius = 0

        block, block_margin, _ink = self.title_block(width * 0.33, sub_style="tag",
                                                     main_fill=INK, sub_fill=INK, shadow=None)
        block_y = int(height * 0.34)
        base.alpha_composite(block, (int(width * 0.055) - block_margin, block_y - block_margin))
        small = ImageFont.load_default(size=max(9, int(13 * s)))
        draw.text((int(width * 0.055), int(height * 0.80)), "SELECTED COVERS",
                  font=small, fill=(25, 25, 25, 150))
        draw.line([(int(width * 0.055), int(height * 0.79)), (split - int(width * 0.04),
                                                             int(height * 0.79))],
                  fill=(25, 25, 25, 120), width=max(1, int(1 * s)))

        inner = (self.box[2] - self.box[0], self.box[3] - self.box[1])
        self.cards = [_card(self, index, inner, 0, None, 0) for index in range(self.count)]
        self._bg = base
        self._static = self._compose(0.0, animate=False)

    def _compose(self, phase, animate=True):
        canvas = self._bg.copy()
        current, following, progress = beats(phase, self.count, hold=0.68, curve=ease_in_out)
        if not animate:
            current, following, progress = 0, 0, 0.0
        width = self.box[2] - self.box[0]
        height = self.box[3] - self.box[1]
        layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        offset = int(round(-progress * width))
        layer.paste(self.cards[current], (offset, 0), self.cards[current])
        layer.paste(self.cards[following], (offset + width, 0), self.cards[following])
        canvas.alpha_composite(layer, (self.box[0], self.box[1]))
        return canvas

    def frame(self, phase):
        return self._static if not self.animated else self._compose(phase).convert("RGB")


# ---------------------------------------------------------------- 风格 20：影院


class Cinema(Cover):
    """整幅虚化剧照压暗，左上大标题，底下一排海报整体左移换位。"""

    def prepare(self):
        width, height, s = self.W, self.H, self.s
        accent = tuple(self.accent or (235, 200, 120))
        ground = self.picture(0).cover(self.size).filter(ImageFilter.GaussianBlur(max(2.0, 9 * s)))
        ground = ImageEnhance.Brightness(ground).enhance(0.48).convert("RGBA")
        shade = Image.new("RGBA", self.size, (0, 0, 0, 0))
        draw = ImageDraw.Draw(shade)
        for y in range(height):
            ratio = y / float(height)
            alpha = int(175 * max(0.0, (ratio - 0.30) / 0.70) ** 1.5 + 80 * max(0.0, (0.35 - ratio) / 0.35) ** 1.2)
            draw.line([(0, y), (width, y)], fill=(0, 0, 0, alpha))
        ground.alpha_composite(shade)

        block, block_margin, _ink = self.title_block(width * 0.52, sub_style="tag",
                                                     shadow=self.text_shadow(170))
        ground.alpha_composite(block, (int(width * 0.06) - block_margin,
                                       int(height * 0.095) - block_margin))
        draw = ImageDraw.Draw(ground)
        draw.line([(int(width * 0.062), int(height * 0.085)),
                   (int(width * 0.062) + int(width * 0.08), int(height * 0.085))],
                  fill=accent + (240,), width=max(2, int(4 * s)))

        self.poster_h = int(height * 0.215)
        self.poster_w = int(self.poster_h * 0.70)
        self.gap = int(width * 0.014)
        self.radius = int(9 * s)
        total = self.poster_w * 5 + self.gap * 4
        self.start_x = int((width - total) / 2)
        self.row_y = height - int(height * 0.085) - self.poster_h
        for slot in range(5):
            x = self.start_x + slot * (self.poster_w + self.gap)
            box = (x, self.row_y, x + self.poster_w, self.row_y + self.poster_h)
            ground.alpha_composite(shadow_layer(self.size, box, self.radius, int(12 * s), 0.6,
                                                int(6 * s)))
            ground.alpha_composite(_plate((self.poster_w, self.poster_h), self.radius, (14, 14, 16),
                                          (255, 255, 255, 70), max(1, int(1 * s))), (x, self.row_y))
        self.cards = [_card(self, index, (self.poster_w, self.poster_h), self.radius,
                            (255, 255, 255, 55), max(1, int(1 * s)))
                      for index in range(self.count)]
        self._bg = ground
        self._static = self._compose(0.0, animate=False)

    def _compose(self, phase, animate=True):
        canvas = self._bg.copy()
        current, following, progress = beats(phase, self.count, hold=0.64, curve=ease_in_out)
        if not animate:
            current, following, progress = 0, 0, 0.0
        step = self.poster_w + self.gap
        for slot in range(5):
            index = (current + slot) % self.count
            nxt = (following + slot) % self.count
            x = self.start_x + slot * step
            box = (x, self.row_y, x + self.poster_w, self.row_y + self.poster_h)
            _swap(canvas, self.cards, box, self.radius, progress, index, nxt, axis="x")
        return canvas

    def frame(self, phase):
        return self._static if not self.animated else self._compose(phase).convert("RGB")


# ---------------------------------------------------------------- 风格 21：聚光


class Spotlight(Cover):
    """黑底一束聚光，左边一张带白边的大海报，右边片名，海报淡入淡出。"""

    def prepare(self):
        width, height, s = self.W, self.H, self.s
        accent = tuple(self.accent or (232, 196, 128))
        base = _gradient(self.size, (6, 6, 8), (16, 16, 20)).convert("RGBA")
        base.alpha_composite(_glow(self.size, (int(width * 0.32), int(height * 0.42)),
                                   int(width * 0.34), (255, 240, 210), int(34 * self.ratio)))

        poster_h = int(height * 0.68)
        poster_w = int(poster_h * 0.70)
        x0, y0 = int(width * 0.075), int(height * 0.16)
        self.box = (x0, y0, x0 + poster_w, y0 + poster_h)
        self.radius = max(2, int(2 * s))
        base.alpha_composite(shadow_layer(self.size, self.box, self.radius, int(30 * s), 0.65,
                                          int(14 * s)))
        base.alpha_composite(_plate((poster_w, poster_h), self.radius, (10, 10, 12),
                                    (245, 240, 230, 235), max(1, int(2 * s))), (x0, y0))

        text_x = int(width * 0.50)
        small = ImageFont.load_default(size=max(9, int(13 * s)))
        draw = ImageDraw.Draw(base)
        draw.text((text_x, int(height * 0.245)), "NOW SHOWING", font=small,
                  fill=accent + (220,))
        block, block_margin, _ink = self.title_block(width * 0.42, sub_style="text",
                                                     shadow=self.text_shadow(120))
        base.alpha_composite(block, (text_x - block_margin, int(height * 0.30) - block_margin))
        draw = ImageDraw.Draw(base)
        draw.line([(text_x, int(height * 0.66)), (text_x + int(width * 0.10), int(height * 0.66))],
                  fill=accent + (200,), width=max(1, int(2 * s)))
        draw.text((text_x, int(height * 0.70)), "MCOVER COLLECTION", font=small,
                  fill=(220, 216, 208, 130))

        self.cards = [_card(self, index, (poster_w, poster_h), self.radius, None, 0)
                      for index in range(self.count)]
        self._bg = base
        self._static = self._compose(0.0, animate=False)

    def _compose(self, phase, animate=True):
        canvas = self._bg.copy()
        current, following, progress = beats(phase, self.count, hold=0.70, curve=ease_in_out)
        if not animate:
            current, following, progress = 0, 0, 0.0
        width, height = self.box[2] - self.box[0], self.box[3] - self.box[1]
        layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        first = self.cards[current].convert("RGBA")
        second = self.cards[following].convert("RGBA")
        blended = Image.blend(first.convert("RGB"), second.convert("RGB"), progress).convert("RGBA")
        layer.paste(blended, (0, 0), rounded_mask((width, height), self.radius))
        canvas.alpha_composite(layer, (self.box[0], self.box[1]))
        return canvas

    def frame(self, phase):
        return self._static if not self.animated else self._compose(phase).convert("RGB")


# ---------------------------------------------------------------- 风格 22：海报墙


class Wall(Cover):
    """深色墙面上 4x2 张海报，各自错开时间纵向替换，底部一行小字。"""

    def prepare(self):
        width, height, s = self.W, self.H, self.s
        accent = tuple(self.accent or (120, 200, 255))
        base = _gradient(self.size, (10, 10, 12), (20, 20, 24)).convert("RGBA")
        draw = ImageDraw.Draw(base)

        cols, rows = 4, 2
        margin_x = int(width * 0.045)
        gap_x, gap_y = int(width * 0.012), int(height * 0.022)
        grid_top = int(height * 0.205)
        grid_bottom = int(height * 0.955)
        cell_h = (grid_bottom - grid_top - gap_y * (rows - 1)) // rows
        cell_w = int(cell_h / 1.42)
        total_w = cell_w * cols + gap_x * (cols - 1)
        start_x = (width - total_w) // 2
        top = grid_top
        self.radius = int(6 * s)
        self.boxes, self.cards = [], []
        for row in range(rows):
            for col in range(cols):
                x = start_x + col * (cell_w + gap_x)
                y = top + row * (cell_h + gap_y)
                box = (x, y, x + cell_w, y + cell_h)
                self.boxes.append(box)
                base.alpha_composite(shadow_layer(self.size, box, self.radius, int(12 * s), 0.5,
                                                  int(5 * s)))
                base.alpha_composite(_plate((cell_w, cell_h), self.radius, (16, 16, 18),
                                            (255, 255, 255, 45), max(1, int(1 * s))), (x, y))
                self.cards.append([_card(self, i, (cell_w, cell_h), self.radius,
                                         (255, 255, 255, 40), max(1, int(1 * s)))
                                   for i in range(self.count)])

        block, block_margin, _ink = self.title_block(width * 0.36, sub_style="tag",
                                                     shadow=self.text_shadow(140))
        base.alpha_composite(block, (margin_x - block_margin, int(height * 0.035) - block_margin))
        draw.line([(width - margin_x - int(width * 0.10), int(height * 0.055)),
                   (width - margin_x, int(height * 0.055))],
                  fill=accent + (230,), width=max(2, int(3 * s)))

        self._bg = base
        self._static = self._compose(0.0, animate=False)

    def _compose(self, phase, animate=True):
        canvas = self._bg.copy()
        for index, box in enumerate(self.boxes):
            if animate:
                local = (phase + index * 0.11) % 1.0
                cur, nxt, progress = beats(local, self.count, hold=0.72, curve=ease_in_out)
            else:
                cur, nxt, progress = index % self.count, index % self.count, 0.0
            _swap(canvas, self.cards[index], box, self.radius, progress, cur, nxt, axis="y")
        return canvas

    def frame(self, phase):
        return self._static if not self.animated else self._compose(phase).convert("RGB")


# ---------------------------------------------------------------- 风格 23：竖排


class Vertical(Cover):
    """米色纸面上竖排片名，右侧一张带白边的竖版海报，向上滑换。"""

    def prepare(self):
        width, height, s = self.W, self.H, self.s
        accent = tuple(self.accent or (176, 56, 44))
        base = _paper(self.size, (244, 239, 227), 3.5).convert("RGBA")
        draw = ImageDraw.Draw(base)

        poster_h = int(height * 0.80)
        poster_w = int(poster_h * 0.70)
        x0 = width - int(width * 0.075) - poster_w
        y0 = int(height * 0.10)
        self.box = (x0, y0, x0 + poster_w, y0 + poster_h)
        self.radius = max(2, int(2 * s))
        base.alpha_composite(shadow_layer(self.size, self.box, self.radius, int(24 * s), 0.30,
                                          int(12 * s)))
        base.paste((252, 250, 244, 255), (x0 - int(width * 0.010), y0 - int(height * 0.012),
                                          self.box[2] + int(width * 0.010),
                                          self.box[3] + int(height * 0.012)))
        base.alpha_composite(_plate((poster_w, poster_h), self.radius, (235, 232, 225), None, 0),
                             (x0, y0))

        main_text = str(self.title[0] or "").strip()
        font = ImageFont.truetype(self.fonts[0], int(height * 0.115))
        step = int(height * 0.132)
        x = int(width * 0.195)
        y = int(height * 0.10)
        draw.line([(int(width * 0.140), int(height * 0.10)),
                   (int(width * 0.140), int(height * 0.10) + step * min(6, max(1, len(main_text))) - int(height * 0.02))],
                  fill=accent + (220,), width=max(1, int(3 * s)))
        for char in main_text[:6]:
            draw.text((x, y), char, font=font, fill=INK + (255,), anchor="ma")
            y += step
        draw.line([(int(width * 0.195), y + int(height * 0.02)),
                   (int(width * 0.195), y + int(height * 0.085))],
                  fill=(30, 28, 26, 120), width=max(1, int(1 * s)))

        small = ImageFont.load_default(size=max(9, int(13 * s)))
        draw.line([(int(width * 0.075), int(height * 0.858)), (int(width * 0.075) + int(width * 0.09),
                                                             int(height * 0.858))],
                  fill=(30, 28, 26, 150), width=max(1, int(1 * s)))
        draw.text((int(width * 0.075), int(height * 0.875)), "VERTICAL · MCOVER",
                  font=small, fill=(30, 28, 26, 150))
        seal = int(width * 0.048)
        seal_y = int(height * 0.72)
        draw.rectangle([int(width * 0.078), seal_y, int(width * 0.078) + seal, seal_y + seal],
                       fill=accent + (235,))
        draw.text((int(width * 0.078) + seal // 2, seal_y + seal // 2), "MC",
                  font=small, fill=(250, 246, 238, 255), anchor="mm")

        self.cards = [_card(self, index, (poster_w, poster_h), self.radius, None, 0)
                      for index in range(self.count)]
        self._bg = base
        self._static = self._compose(0.0, animate=False)

    def _compose(self, phase, animate=True):
        canvas = self._bg.copy()
        current, following, progress = beats(phase, self.count, hold=0.68, curve=ease_in_out)
        if not animate:
            current, following, progress = 0, 0, 0.0
        _swap(canvas, self.cards, self.box, self.radius, progress, current, following, axis="y")
        return canvas

    def frame(self, phase):
        return self._static if not self.animated else self._compose(phase).convert("RGB")


# ---------------------------------------------------------------- 风格 24：毛玻璃


class Glass(Cover):
    """彩色网格渐变底，左边大海报，右边一块磨砂玻璃卡片放标题。"""

    def prepare(self):
        width, height, s = self.W, self.H, self.s
        accent = tuple(self.accent or (150, 130, 255))
        base = _gradient(self.size, (16, 14, 28), (10, 12, 22)).convert("RGBA")
        base.alpha_composite(_glow(self.size, (int(width * 0.18), int(height * 0.18)),
                                   int(width * 0.34), accent, 120))
        base.alpha_composite(_glow(self.size, (int(width * 0.86), int(height * 0.78)),
                                   int(width * 0.32), (255, 92, 160), 90))
        base.alpha_composite(_glow(self.size, (int(width * 0.70), int(height * 0.10)),
                                   int(width * 0.24), (80, 210, 230), 70))

        poster_h = int(height * 0.66)
        poster_w = int(poster_h * 0.70)
        x0, y0 = int(width * 0.075), int(height * 0.17)
        self.box = (x0, y0, x0 + poster_w, y0 + poster_h)
        self.radius = int(28 * s)
        base.alpha_composite(shadow_layer(self.size, self.box, self.radius, int(30 * s), 0.55,
                                          int(16 * s)))

        panel = (self.box[2] + int(width * 0.045), int(height * 0.20),
                 width - int(width * 0.075), int(height * 0.80))
        blur = base.crop(panel).filter(ImageFilter.GaussianBlur(max(3.0, 18 * s)))
        frost = Image.new("RGBA", blur.size, (255, 255, 255, 26))
        glass = Image.alpha_composite(blur.convert("RGBA"), frost)
        glass.alpha_composite(border_layer(blur.size, int(24 * s), (255, 255, 255, 95),
                                           max(1, int(2 * s))))
        base.alpha_composite(glass, (panel[0], panel[1]))

        block_max = panel[2] - panel[0] - int(width * 0.06)
        block, block_margin, _ink = self.title_block(block_max, sub_style="tag",
                                                     shadow=self.text_shadow(90))
        base.alpha_composite(block, (panel[0] + int(width * 0.03) - block_margin,
                                     panel[1] + int(height * 0.06) - block_margin))

        small = ImageFont.load_default(size=max(9, int(13 * s)))
        draw = ImageDraw.Draw(base)
        stats = (("COLLECTION", "27 STYLES"), ("FORMAT", "4K · HDR"), ("SOURCE", "EMBY"))
        stat_y = panel[1] + int(height * 0.30)
        for label, value in stats:
            draw.line([(panel[0] + int(width * 0.03), stat_y),
                       (panel[2] - int(width * 0.03), stat_y)],
                      fill=(255, 255, 255, 45), width=max(1, int(1 * s)))
            draw.text((panel[0] + int(width * 0.03), stat_y + int(height * 0.014)), label,
                      font=small, fill=(230, 228, 240, 140))
            draw.text((panel[2] - int(width * 0.03), stat_y + int(height * 0.014)), value,
                      font=small, fill=(255, 255, 255, 215), anchor="ra")
            stat_y += int(height * 0.075)
        draw.text((panel[0] + int(width * 0.03), panel[3] - int(height * 0.075)),
                  "GLASS · MCOVER", font=small, fill=(255, 255, 255, 150))
        draw.line([(panel[0] + int(width * 0.03), panel[3] - int(height * 0.095)),
                   (panel[0] + int(width * 0.03) + int(width * 0.08), panel[3] - int(height * 0.095))],
                  fill=accent + (220,), width=max(1, int(2 * s)))

        self.cards = [_card(self, index, (poster_w, poster_h), self.radius, None, 0)
                      for index in range(self.count)]
        self._bg = base
        self._static = self._compose(0.0, animate=False)

    def _compose(self, phase, animate=True):
        canvas = self._bg.copy()
        current, following, progress = beats(phase, self.count, hold=0.70, curve=ease_in_out)
        if not animate:
            current, following, progress = 0, 0, 0.0
        width, height = self.box[2] - self.box[0], self.box[3] - self.box[1]
        layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        offset = int(round(-progress * height))
        layer.paste(self.cards[current], (0, offset), self.cards[current])
        layer.paste(self.cards[following], (0, offset + height), self.cards[following])
        cut = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        cut.paste(layer, (0, 0), rounded_mask((width, height), self.radius))
        canvas.alpha_composite(cut, (self.box[0], self.box[1]))
        return canvas

    def frame(self, phase):
        return self._static if not self.animated else self._compose(phase).convert("RGB")


# ---------------------------------------------------------------- 风格 25：便当盒


class Bento(Cover):
    """浅灰底上一组圆角便当盒：左边大图，右上是标题块，右下两格小图。"""

    def prepare(self):
        width, height, s = self.W, self.H, self.s
        accent = tuple(self.accent or (88, 221, 163))
        base = Image.new("RGBA", self.size, (242, 242, 246, 255))
        draw = ImageDraw.Draw(base)

        margin = int(width * 0.045)
        gap = int(width * 0.018)
        hero = (margin, margin, margin + int(width * 0.46), height - margin)
        self.radius = int(26 * s)
        base.alpha_composite(shadow_layer(self.size, hero, self.radius, int(18 * s), 0.16,
                                          int(8 * s)))
        base.alpha_composite(_plate((hero[2] - hero[0], hero[3] - hero[1]), self.radius,
                                    (250, 250, 252), None, 0), (hero[0], hero[1]))

        right_x = hero[2] + gap
        right_w = width - margin - right_x
        title_h = int(height * 0.40)
        title_tile = (right_x, margin, right_x + right_w, margin + title_h)
        base.alpha_composite(shadow_layer(self.size, title_tile, self.radius, int(16 * s), 0.14,
                                          int(6 * s)))
        draw.rounded_rectangle(title_tile, radius=self.radius, fill=(255, 255, 255, 255))
        block, block_margin, _ink = self.title_block(right_w - int(width * 0.05), sub_style="tag",
                                                     main_fill=INK, sub_fill=INK, shadow=None)
        base.alpha_composite(block, (right_x + int(width * 0.025) - block_margin,
                                     margin + int(height * 0.05) - block_margin))

        chip_top = title_tile[3] + gap
        chip = (right_x, chip_top, right_x + int(right_w * 0.26),
                chip_top + int(height * 0.11))
        draw.rounded_rectangle(chip, radius=int(18 * s), fill=accent + (255,))
        small = ImageFont.load_default(size=max(9, int(13 * s)))
        draw.text(((chip[0] + chip[2]) / 2, (chip[1] + chip[3]) / 2), "27 STYLES",
                  font=small, fill=INK + (255,), anchor="mm")

        thumb_top = chip_top
        thumb_h = height - margin - thumb_top
        thumb_w = int((right_w - (chip[2] - right_x) - gap * 2) / 2)
        x_start = chip[2] + gap
        self.thumb_boxes, self.thumb_cards = [], []
        for index in range(2):
            x = x_start + index * (thumb_w + gap)
            box = (x, thumb_top, x + thumb_w, thumb_top + thumb_h)
            self.thumb_boxes.append(box)
            base.alpha_composite(shadow_layer(self.size, box, int(18 * s), int(14 * s), 0.14,
                                              int(5 * s)))
            base.alpha_composite(_plate((thumb_w, thumb_h), int(18 * s), (250, 250, 252), None, 0),
                                 (x, thumb_top))
            self.thumb_cards.append([_card(self, i, (thumb_w, thumb_h), int(18 * s),
                                           (255, 255, 255, 120), max(1, int(1 * s)))
                                     for i in range(self.count)])

        hero_size = (hero[2] - hero[0], hero[3] - hero[1])
        self.hero = hero
        self.hero_cards = [_card(self, index, hero_size, self.radius, None, 0)
                           for index in range(self.count)]
        self._bg = base
        self._static = self._compose(0.0, animate=False)

    def _compose(self, phase, animate=True):
        canvas = self._bg.copy()
        current, following, progress = beats(phase, self.count, hold=0.68, curve=ease_in_out)
        if not animate:
            current, following, progress = 0, 0, 0.0
        _swap(canvas, self.hero_cards, self.hero, self.radius, progress, current, following,
              axis="x")
        for index, box in enumerate(self.thumb_boxes):
            local = (phase + 0.3 + index * 0.22) % 1.0
            if animate:
                cur, nxt, p = beats(local, self.count, hold=0.7, curve=ease_in_out)
            else:
                cur, nxt, p = (index + 1) % self.count, (index + 1) % self.count, 0.0
            _swap(canvas, self.thumb_cards[index], box, int(18 * self.s), p, cur, nxt, axis="y")
        return canvas

    def frame(self, phase):
        return self._static if not self.animated else self._compose(phase).convert("RGB")


# ---------------------------------------------------------------- 风格 26：渐变


class Gradient(Cover):
    """高饱和渐变底，右边圆角大海报，左边白色粗标题和一行小字。"""

    def prepare(self):
        width, height, s = self.W, self.H, self.s
        accent = tuple(self.accent or (255, 108, 92))
        top = tuple(min(255, int(value * 0.55 + 40)) for value in accent)
        bottom = (48, 22, 92)
        base = _gradient(self.size, top, bottom).convert("RGBA")
        base.alpha_composite(_glow(self.size, (int(width * 0.85), int(height * 0.12)),
                                   int(width * 0.40), (255, 220, 140), 95))
        rng = np.random.default_rng(31)
        noise = rng.normal(0.0, 4.0, (height, width, 1))
        base = Image.fromarray(np.clip(np.asarray(base.convert("RGB"), dtype=np.float32) + noise,
                                       0, 255).astype(np.uint8), "RGB").convert("RGBA")

        poster_h = int(height * 0.68)
        poster_w = int(poster_h * 0.70)
        x0 = width - int(width * 0.075) - poster_w
        y0 = int(height * 0.16)
        self.box = (x0, y0, x0 + poster_w, y0 + poster_h)
        self.radius = int(24 * s)
        base.alpha_composite(shadow_layer(self.size, self.box, self.radius, int(34 * s), 0.5,
                                          int(18 * s)))
        base.paste((255, 255, 255, 255), (x0 - int(width * 0.008), y0 - int(height * 0.010),
                                          self.box[2] + int(width * 0.008),
                                          self.box[3] + int(height * 0.010)))
        base.alpha_composite(_plate((poster_w, poster_h), self.radius, (240, 236, 230), None, 0),
                             (x0, y0))

        block, block_margin, _ink = self.title_block(width * 0.44, sub_style="text",
                                                     shadow=self.text_shadow(90))
        base.alpha_composite(block, (int(width * 0.07) - block_margin,
                                     int(height * 0.25) - block_margin))
        small = ImageFont.load_default(size=max(9, int(13 * s)))
        draw = ImageDraw.Draw(base)
        draw.text((int(width * 0.07), int(height * 0.78)), "GRADIENT COLLECTION",
                  font=small, fill=(255, 255, 255, 190))
        draw.line([(int(width * 0.07), int(height * 0.765)), (int(width * 0.07) + int(width * 0.10),
                                                             int(height * 0.765))],
                  fill=(255, 255, 255, 200), width=max(1, int(2 * s)))

        self.cards = [_card(self, index, (poster_w, poster_h), self.radius, None, 0)
                      for index in range(self.count)]
        self._bg = base
        self._static = self._compose(0.0, animate=False)

    def _compose(self, phase, animate=True):
        canvas = self._bg.copy()
        current, following, progress = beats(phase, self.count, hold=0.68, curve=ease_in_out)
        if not animate:
            current, following, progress = 0, 0, 0.0
        _swap(canvas, self.cards, self.box, self.radius, progress, current, following, axis="y")
        return canvas

    def frame(self, phase):
        return self._static if not self.animated else self._compose(phase).convert("RGB")


# ---------------------------------------------------------------- 风格 27：大字


class Type(Cover):
    """黑底超大标题，右下角一排海报，极简潮流海报感。"""

    def prepare(self):
        width, height, s = self.W, self.H, self.s
        accent = tuple(self.accent or (255, 92, 70))
        base = Image.new("RGBA", self.size, (12, 12, 14, 255))
        draw = ImageDraw.Draw(base)

        main_text = str(self.title[0] or "").strip()
        font_size = int(height * 0.235)
        font = ImageFont.truetype(self.fonts[0], font_size)
        while font.getlength(main_text) > width * 0.86 and font_size > 20:
            font_size -= 4
            font = ImageFont.truetype(self.fonts[0], font_size)
        draw.text((int(width * 0.07), int(height * 0.155)), main_text, font=font,
                  fill=(245, 244, 240, 255))

        sub_text = str(self.title[1] or "").strip()
        small = ImageFont.load_default(size=max(10, int(15 * s)))
        if sub_text:
            draw.text((int(width * 0.075), int(height * 0.115)), sub_text.upper(),
                      font=small, fill=(200, 198, 192, 190))
        draw.line([(int(width * 0.07), int(height * 0.545)), (int(width * 0.07) + int(width * 0.14),
                                                             int(height * 0.545))],
                  fill=accent + (235,), width=max(2, int(5 * s)))

        self.poster_h = int(height * 0.235)
        self.poster_w = int(self.poster_h * 0.70)
        self.gap = int(width * 0.014)
        total = self.poster_w * 5 + self.gap * 4
        self.start_x = width - int(width * 0.07) - total
        self.row_y = height - int(height * 0.085) - self.poster_h
        self.radius = int(10 * s)
        for slot in range(5):
            x = self.start_x + slot * (self.poster_w + self.gap)
            box = (x, self.row_y, x + self.poster_w, self.row_y + self.poster_h)
            base.alpha_composite(_plate((self.poster_w, self.poster_h), self.radius, (18, 18, 20),
                                        (255, 255, 255, 60), max(1, int(1 * s))), (x, self.row_y))
            base.alpha_composite(shadow_layer(self.size, box, self.radius, int(12 * s), 0.5,
                                              int(5 * s)))
        self.cards = [_card(self, index, (self.poster_w, self.poster_h), self.radius,
                            (255, 255, 255, 50), max(1, int(1 * s)))
                      for index in range(self.count)]
        self._bg = base
        self._static = self._compose(0.0, animate=False)

    def _compose(self, phase, animate=True):
        canvas = self._bg.copy()
        current, following, progress = beats(phase, self.count, hold=0.66, curve=ease_in_out)
        if not animate:
            current, following, progress = 0, 0, 0.0
        step = self.poster_w + self.gap
        for slot in range(5):
            index = (current + slot) % self.count
            nxt = (following + slot) % self.count
            x = self.start_x + slot * step
            box = (x, self.row_y, x + self.poster_w, self.row_y + self.poster_h)
            _swap(canvas, self.cards, box, self.radius, progress, index, nxt, axis="x")
        return canvas

    def frame(self, phase):
        return self._static if not self.animated else self._compose(phase).convert("RGB")


# ---------------------------------------------------------------- 风格 28：时间轴


class Timeline(Cover):
    """深色底上一条时间轴，五张海报挂在轴上方，整体左移换位。"""

    def prepare(self):
        width, height, s = self.W, self.H, self.s
        accent = tuple(self.accent or (120, 200, 255))
        base = _gradient(self.size, (8, 10, 16), (18, 16, 24)).convert("RGBA")
        draw = ImageDraw.Draw(base)

        block, block_margin, _ink = self.title_block(width * 0.44, sub_style="tag",
                                                     shadow=self.text_shadow(120))
        base.alpha_composite(block, (int(width * 0.06) - block_margin,
                                     int(height * 0.075) - block_margin))

        axis_y = int(height * 0.80)
        draw.line([(int(width * 0.06), axis_y), (int(width * 0.94), axis_y)],
                  fill=(255, 255, 255, 80), width=max(1, int(2 * s)))
        for index in range(6):
            x = int(width * (0.06 + index * 0.176))
            draw.line([(x, axis_y - int(height * 0.012)), (x, axis_y + int(height * 0.012))],
                      fill=accent + (200,), width=max(1, int(2 * s)))

        self.poster_h = int(height * 0.38)
        self.poster_w = int(self.poster_h * 0.70)
        self.gap = int(width * 0.016)
        self.radius = int(10 * s)
        total = self.poster_w * 5 + self.gap * 4
        self.start_x = int((width - total) / 2)
        self.row_y = axis_y - int(height * 0.045) - self.poster_h
        for slot in range(5):
            x = self.start_x + slot * (self.poster_w + self.gap)
            box = (x, self.row_y, x + self.poster_w, self.row_y + self.poster_h)
            base.alpha_composite(shadow_layer(self.size, box, self.radius, int(14 * s), 0.55,
                                              int(7 * s)))
            base.alpha_composite(_plate((self.poster_w, self.poster_h), self.radius, (14, 14, 18),
                                        (255, 255, 255, 55), max(1, int(1 * s))), (x, self.row_y))
        self.cards = [_card(self, index, (self.poster_w, self.poster_h), self.radius,
                            (255, 255, 255, 45), max(1, int(1 * s)))
                      for index in range(self.count)]
        self._bg = base
        self._static = self._compose(0.0, animate=False)

    def _compose(self, phase, animate=True):
        canvas = self._bg.copy()
        current, following, progress = beats(phase, self.count, hold=0.66, curve=ease_in_out)
        if not animate:
            current, following, progress = 0, 0, 0.0
        step = self.poster_w + self.gap
        for slot in range(5):
            index = (current + slot) % self.count
            nxt = (following + slot) % self.count
            x = self.start_x + slot * step
            box = (x, self.row_y, x + self.poster_w, self.row_y + self.poster_h)
            _swap(canvas, self.cards, box, self.radius, progress, index, nxt, axis="x")
        return canvas

    def frame(self, phase):
        return self._static if not self.animated else self._compose(phase).convert("RGB")


# ---------------------------------------------------------------- 风格 29：画中画


class Pip(Cover):
    """虚化背景上一张大图，右上角一张小图叠着，标题压在下沿。"""

    def prepare(self):
        width, height, s = self.W, self.H, self.s
        accent = tuple(self.accent or (250, 210, 120))
        ground = self.picture(0).cover(self.size).filter(ImageFilter.GaussianBlur(max(2.0, 12 * s)))
        base = ImageEnhance.Brightness(ground).enhance(0.42).convert("RGBA")
        scrim = Image.new("RGBA", self.size, (0, 0, 0, 0))
        draw = ImageDraw.Draw(scrim)
        for y in range(int(height * 0.45), height):
            ratio = max(0.0, (y - height * 0.45) / (height * 0.55))
            draw.line([(0, y), (width, y)], fill=(0, 0, 0, int(150 * ratio ** 1.3)))
        base.alpha_composite(scrim)

        poster_h = int(height * 0.76)
        poster_w = int(width * 0.30)
        x0, y0 = int(width * 0.065), int(height * 0.12)
        self.box = (x0, y0, x0 + poster_w, y0 + poster_h)
        self.radius = int(14 * s)
        base.alpha_composite(shadow_layer(self.size, self.box, self.radius, int(26 * s), 0.6,
                                          int(12 * s)))
        base.paste((250, 248, 242, 255), (x0 - int(width * 0.006), y0 - int(height * 0.010),
                                          self.box[2] + int(width * 0.006),
                                          self.box[3] + int(height * 0.010)))
        base.alpha_composite(_plate((poster_w, poster_h), self.radius, (235, 232, 226), None, 0),
                             (x0, y0))

        inset_w = int(width * 0.16)
        inset_h = int(inset_w * 1.42)
        self.inset_box = (self.box[2] - int(width * 0.09), y0 - int(height * 0.045),
                          self.box[2] - int(width * 0.09) + inset_w,
                          y0 - int(height * 0.045) + inset_h)
        self.inset_radius = int(10 * s)
        base.alpha_composite(shadow_layer(self.size, self.inset_box, self.inset_radius,
                                          int(20 * s), 0.55, int(9 * s)))
        base.alpha_composite(_plate((inset_w, inset_h), self.inset_radius, (250, 248, 242),
                                    (255, 255, 255, 235), max(1, int(3 * s))),
                             (self.inset_box[0], self.inset_box[1]))

        block, block_margin, _ink = self.title_block(width * 0.40, sub_style="tag",
                                                     shadow=self.text_shadow(150))
        base.alpha_composite(block, (int(width * 0.44) - block_margin,
                                     int(height * 0.42) - block_margin))
        small = ImageFont.load_default(size=max(9, int(13 * s)))
        draw = ImageDraw.Draw(base)
        draw.text((int(width * 0.065), int(height * 0.90)), "PICTURE IN PICTURE",
                  font=small, fill=(230, 226, 216, 150))

        self.cards = [_card(self, index, (poster_w, poster_h), self.radius, None, 0)
                      for index in range(self.count)]
        inset_inner = (inset_w - int(8 * s), inset_h - int(8 * s))
        self.inset_cards = [_card(self, index, inset_inner, self.inset_radius, None, 0)
                            for index in range(self.count)]
        self._bg = base
        self._static = self._compose(0.0, animate=False)

    def _compose(self, phase, animate=True):
        canvas = self._bg.copy()
        current, following, progress = beats(phase, self.count, hold=0.66, curve=ease_in_out)
        if not animate:
            current, following, progress = 0, 1, 0.0
        _swap(canvas, self.cards, self.box, self.radius, progress, current, following, axis="x")
        inner = self.inset_cards
        ix = self.inset_box[0] + int(4 * self.s)
        iy = self.inset_box[1] + int(4 * self.s)
        canvas.alpha_composite(inner[following % self.count], (ix, iy))
        return canvas

    def frame(self, phase):
        return self._static if not self.animated else self._compose(phase).convert("RGB")


# ---------------------------------------------------------------- 风格 30：色卡


class Palette(Cover):
    """海报主色拉成整幅竖色条，右边一张白边海报，标题压在色条上。"""

    def prepare(self):
        width, height, s = self.W, self.H, self.s
        source = self.picture(0).main.image.copy()
        sample = source.resize((96, 96), Image.Resampling.BILINEAR).quantize(colors=6)
        palette = sample.getpalette()[:18]
        colors = []
        for index in range(0, 18, 3):
            colors.append(tuple(palette[index:index + 3]))
        if not colors:
            colors = [(60, 60, 70), (110, 90, 120), (200, 170, 120), (30, 30, 40), (150, 60, 60)]

        base = Image.new("RGBA", self.size, colors[0] + (255,))
        draw = ImageDraw.Draw(base)
        widths = [0.24, 0.20, 0.18, 0.14, 0.12, 0.12]
        x = 0
        for index, color in enumerate(colors):
            w = int(width * widths[index % len(widths)])
            draw.rectangle([x, 0, min(width, x + w), height], fill=color + (255,))
            x += w
        if x < width:
            draw.rectangle([x, 0, width, height], fill=colors[-1] + (255,))
        base = ImageEnhance.Color(base).enhance(1.35)
        base = Image.alpha_composite(base, Image.new("RGBA", self.size, (0, 0, 0, 70)))
        scrim = Image.new("RGBA", self.size, (0, 0, 0, 0))
        scrim_draw = ImageDraw.Draw(scrim)
        for y in range(height):
            pass
        for x in range(int(width * 0.55)):
            alpha = int(120 * (1 - x / (width * 0.55)) ** 1.4)
            scrim_draw.line([(x, 0), (x, height)], fill=(6, 8, 12, alpha))
        base = Image.alpha_composite(base, scrim)

        poster_h = int(height * 0.72)
        poster_w = int(poster_h * 0.70)
        x0 = width - int(width * 0.07) - poster_w
        y0 = int(height * 0.14)
        self.box = (x0, y0, x0 + poster_w, y0 + poster_h)
        self.radius = int(16 * s)
        base.alpha_composite(shadow_layer(self.size, self.box, self.radius, int(28 * s), 0.55,
                                          int(14 * s)))
        base.paste((252, 250, 246, 255), (x0 - int(width * 0.008), y0 - int(height * 0.012),
                                          self.box[2] + int(width * 0.008),
                                          self.box[3] + int(height * 0.012)))
        base.alpha_composite(_plate((poster_w, poster_h), self.radius, (230, 228, 222), None, 0),
                             (x0, y0))

        block, block_margin, _ink = self.title_block(width * 0.40, sub_style="tag",
                                                     shadow=self.text_shadow(120))
        base.alpha_composite(block, (int(width * 0.06) - block_margin,
                                     int(height * 0.35) - block_margin))
        small = ImageFont.load_default(size=max(9, int(13 * s)))
        draw = ImageDraw.Draw(base)
        for index, color in enumerate(colors[:5]):
            cx = int(width * 0.062) + index * int(width * 0.035)
            draw.rectangle([cx, int(height * 0.74), cx + int(width * 0.022),
                            int(height * 0.74) + int(width * 0.022)], fill=color + (255,))
        draw.text((int(width * 0.062), int(height * 0.79)), "PALETTE · MCOVER",
                  font=small, fill=(255, 255, 255, 170))

        self.cards = [_card(self, index, (poster_w, poster_h), self.radius, None, 0)
                      for index in range(self.count)]
        self._bg = base
        self._static = self._compose(0.0, animate=False)

    def _compose(self, phase, animate=True):
        canvas = self._bg.copy()
        current, following, progress = beats(phase, self.count, hold=0.68, curve=ease_in_out)
        if not animate:
            current, following, progress = 0, 0, 0.0
        _swap(canvas, self.cards, self.box, self.radius, progress, current, following, axis="y")
        return canvas

    def frame(self, phase):
        return self._static if not self.animated else self._compose(phase).convert("RGB")


# ---------------------------------------------------------------- 风格 31：折页


class Fold(Cover):
    """海报切成四条竖幅，像折屏一样错落，换图时一条条上下滑动。"""

    def prepare(self):
        width, height, s = self.W, self.H, self.s
        accent = tuple(self.accent or (230, 190, 120))
        base = _gradient(self.size, (10, 12, 14), (22, 20, 18)).convert("RGBA")

        block, block_margin, _ink = self.title_block(width * 0.40, sub_style="tag",
                                                     shadow=self.text_shadow(120))
        base.alpha_composite(block, (int(width * 0.06) - block_margin,
                                     int(height * 0.10) - block_margin))

        self.panels = 4
        self.gap = int(width * 0.008)
        target_w = int(width * 0.52)
        self.panel_w = (target_w - self.gap * (self.panels - 1)) // self.panels
        self.panel_h = int(height * 0.62)
        self.origin_x = int(width * 0.40)
        self.origin_y = int(height * 0.20)
        self.radius = max(2, int(3 * s))
        self.offsets = [0, int(height * 0.03), int(height * 0.015), int(height * 0.045)]

        full_w = self.panel_w * self.panels
        self.cards = []
        for index in range(self.count):
            full = self.fit(index, (full_w, self.panel_h)).convert("RGBA")
            strips = []
            for panel in range(self.panels):
                strip = full.crop((panel * self.panel_w, 0,
                                   (panel + 1) * self.panel_w, self.panel_h))
                cut = Image.new("RGBA", (self.panel_w, self.panel_h), (0, 0, 0, 0))
                cut.paste(strip, (0, 0), rounded_mask((self.panel_w, self.panel_h), self.radius))
                strips.append(cut)
            self.cards.append(strips)

        for panel in range(self.panels):
            x = self.origin_x + panel * (self.panel_w + self.gap)
            box = (x, self.origin_y + self.offsets[panel], x + self.panel_w,
                   self.origin_y + self.offsets[panel] + self.panel_h)
            base.alpha_composite(shadow_layer(self.size, box, self.radius, int(16 * s), 0.5,
                                              int(8 * s)))
        self._bg = base
        self._static = self._compose(0.0, animate=False)

    def _compose(self, phase, animate=True):
        canvas = self._bg.copy()
        current, following, progress = beats(phase, self.count, hold=0.66, curve=ease_in_out)
        if not animate:
            current, following, progress = 0, 0, 0.0
        for panel in range(self.panels):
            x = self.origin_x + panel * (self.panel_w + self.gap)
            y = self.origin_y + self.offsets[panel]
            layer = Image.new("RGBA", (self.panel_w, self.panel_h), (0, 0, 0, 0))
            direction = -1 if panel % 2 else 1
            offset = int(round(direction * progress * self.panel_h * 0.35))
            layer.paste(self.cards[current][panel], (0, offset), self.cards[current][panel])
            canvas.alpha_composite(layer, (x, y))
        return canvas

    def frame(self, phase):
        return self._static if not self.animated else self._compose(phase).convert("RGB")


# ---------------------------------------------------------------- 风格 32-35：库卡

EN_ALIASES = {
    "电影": "Movies", "华语电影": "Chinese Movies", "外语电影": "Foreign Movies",
    "动画电影": "Animated Movies", "纪录电影": "Documentaries",
    "电视剧": "TV Series", "国产剧": "Chinese TV", "欧美剧": "Western TV",
    "日韩剧": "JP-KR TV", "港台剧": "HK-TW TV", "东南亚剧": "Asian TV",
    "动漫": "Anime", "国漫": "Chinese Anime", "日番": "Japanese Anime",
    "日番欧美漫": "Anime & Cartoons", "欧美漫": "Western Animation",
    "儿童": "Kids", "儿童剧": "Kids", "综艺": "Variety", "综艺剧": "Variety",
    "纪录片": "Documentaries", "演唱会": "Concerts", "特摄剧": "Tokusatsu",
    "音乐": "Music", "合集": "Collections", "收藏": "Favorites",
}


def _spaced(draw, xy, text, font, tracking, fill):
    x, y = xy
    for char in text:
        draw.text((x, y), char, font=font, fill=fill)
        x += font.getlength(char) + tracking


class Library(Cover):
    """Emby 那种库封面：虚化底图压暗，左上中文标题 + 英文小字，底下一排海报。"""

    COLS = 6
    ROWS = 1
    ALIGN = "left"
    BORDER = False
    BAR = True
    POSTER_ASPECT = 1.45
    BOTTOM = 0.075
    SNOW = True

    def prepare(self):
        width, height, s = self.W, self.H, self.s
        base = self.picture(0).cover(self.size).filter(ImageFilter.GaussianBlur(max(1.5, 7 * s)))
        base = ImageEnhance.Brightness(base).enhance(0.52).convert("RGBA")

        scrim = Image.new("RGBA", self.size, (0, 0, 0, 0))
        draw = ImageDraw.Draw(scrim)
        for y in range(height):
            ratio = y / float(height)
            bottom = 235 * max(0.0, (ratio - 0.30) / 0.70) ** 1.35
            top = 70 * max(0.0, (0.4 - ratio) / 0.4) ** 1.1
            draw.line([(0, y), (width, y)], fill=(0, 0, 0, int(bottom + top)))
        base.alpha_composite(scrim)

        margin = int(width * 0.045)
        main_text = str(self.title[0] or "").strip()
        sub_text = str(self.title[1] or "").strip()
        if not sub_text or any('\u2e80' <= ch <= '\u9fff' for ch in sub_text):
            sub_text = EN_ALIASES.get(main_text, "")

        main_size = int(self.spec.main_size * s)
        main_font = ImageFont.truetype(self.fonts[0], main_size)
        max_w = width - margin * 2
        while main_size > 16 and main_font.getlength(main_text) > max_w:
            main_size -= 2
            main_font = ImageFont.truetype(self.fonts[0], main_size)
        sub_size = max(10, int(self.spec.sub_size * s))
        sub_font = ImageFont.truetype(self.fonts[1], sub_size)
        sub_tracking = sub_size * 0.10

        title_y = int(height * 0.085)
        draw = ImageDraw.Draw(base)
        sub_y = title_y + int(main_size * 1.30)
        sub_h = sub_font.getbbox("Hg")[3] - sub_font.getbbox("Hg")[1]
        if self.ALIGN == "center":
            draw.text((width / 2 + int(3 * s), title_y + int(5 * s)), main_text, font=main_font,
                      fill=(0, 0, 0, 150), anchor="ma")
            draw.text((width / 2, title_y), main_text, font=main_font, fill=(250, 250, 248, 255),
                      anchor="ma")
            if sub_text:
                total = sum(sub_font.getlength(ch) for ch in sub_text) + sub_tracking * (len(sub_text) - 1)
                _spaced(draw, (width / 2 - total / 2, sub_y), sub_text, sub_font, sub_tracking,
                        (236, 232, 224, 210))
        else:
            draw.text((margin + int(3 * s), title_y + int(5 * s)), main_text, font=main_font,
                      fill=(0, 0, 0, 150))
            draw.text((margin, title_y), main_text, font=main_font, fill=(250, 250, 248, 255))
            if sub_text:
                _spaced(draw, (margin + int(2 * s), sub_y), sub_text, sub_font, sub_tracking,
                        (236, 232, 224, 205))
            if self.BAR:
                bar_y = sub_y + sub_h + int(sub_size * 0.55)
                draw.line([(margin, bar_y), (margin + int(width * 0.045), bar_y)],
                          fill=tuple(self.accent or (240, 200, 120)) + (230,),
                          width=max(2, int(3 * s)))

        cols, rows = self.COLS, self.ROWS
        gap = int(width * 0.012)
        row_gap = int(height * 0.022)
        max_w = (width - margin * 2 - gap * (cols - 1)) // cols
        if rows == 1:
            poster_w = max_w
            poster_h = int(poster_w * self.POSTER_ASPECT)
        else:
            avail = int(height * (1 - self.BOTTOM) - height * 0.345) - row_gap * (rows - 1)
            poster_h = max(40, avail // rows)
            poster_w = min(max_w, int(poster_h / self.POSTER_ASPECT))
        total_h = rows * poster_h + (rows - 1) * row_gap
        total_w = cols * poster_w + gap * (cols - 1)
        start_x = margin if rows == 1 else (width - total_w) // 2
        top_y = height - int(height * self.BOTTOM) - total_h
        self.radius = max(2, int(8 * s))
        self.boxes, self.cards = [], []
        for row in range(rows):
            for col in range(cols):
                x = start_x + col * (poster_w + gap)
                y = top_y + row * (poster_h + row_gap)
                box = (x, y, x + poster_w, y + poster_h)
                self.boxes.append(box)
                base.alpha_composite(shadow_layer(self.size, box, self.radius, int(12 * s), 0.5,
                                                  int(5 * s)))
                border = (255, 255, 255, 210) if self.BORDER else (255, 255, 255, 55)
                base.alpha_composite(_plate((poster_w, poster_h), self.radius, (18, 18, 20), border,
                                            max(1, int(2 * s if self.BORDER else 1 * s))), (x, y))
                card_border = (255, 255, 255, 235) if self.BORDER else (255, 255, 255, 55)
                card_width = max(1, int((4 if self.BORDER else 1) * s))
                self.cards.append([_card(self, i, (poster_w, poster_h), self.radius,
                                         card_border, card_width)
                                   for i in range(self.count)])
        rng = np.random.default_rng(48)
        count = int(width * height / 5200) if self.SNOW else 0
        self.snow = [
            (rng.uniform(0, width), rng.uniform(0, height),
             rng.uniform(0.8, 2.4) * max(0.6, s), rng.uniform(0.35, 1.0),
             int(rng.integers(45, 190)))
            for _ in range(count)
        ]
        self._bg = base
        self._static = self._compose(0.0, animate=False)

    def _snow_layer(self, phase):
        if not self.snow:
            return None
        width, height = self.size
        layer = Image.new("RGBA", self.size, (0, 0, 0, 0))
        draw = ImageDraw.Draw(layer)
        drift = math.sin(phase * math.tau) * width * 0.012
        for x, y, radius, speed, alpha in self.snow:
            yy = (y + phase * height * 0.55 * speed) % (height + 16) - 8
            xx = (x + drift * speed) % width
            draw.ellipse([xx - radius, yy - radius, xx + radius, yy + radius],
                         fill=(255, 255, 255, alpha))
        return layer.filter(ImageFilter.GaussianBlur(max(0.5, 0.7 * self.s)))

    def _compose(self, phase, animate=True):
        canvas = self._bg.copy()
        total = self.COLS * self.ROWS
        current, following, progress = beats(phase, self.count, hold=0.66, curve=ease_in_out)
        if not animate:
            progress = 0.0
            following = current
        step = self.boxes[1][0] - self.boxes[0][0] if len(self.boxes) > 1 else 0
        for index, box in enumerate(self.boxes):
            slot = index % self.COLS
            row = index // self.COLS
            base_index = (current + row * self.COLS + slot) % self.count
            next_index = (following + row * self.COLS + slot) % self.count
            _swap(canvas, self.cards[index], box, self.radius, progress, base_index, next_index,
                  axis="x")
        snow = self._snow_layer(phase if animate else 0.0)
        if snow is not None:
            canvas.alpha_composite(snow)
        return canvas

    def frame(self, phase):
        return self._static if not self.animated else self._compose(phase).convert("RGB")


class LibraryCenter(Library):
    ALIGN = "center"
    COLS = 5
    BAR = False


class LibraryDouble(Library):
    ROWS = 2
    COLS = 6
    BOTTOM = 0.055


class LibraryFrame(Library):
    COLS = 5
    BORDER = True
    POSTER_ASPECT = 1.42
    BOTTOM = 0.09


DESIGN_COVERS = {13: Neon, 14: Film, 15: Geometric, 16: Minimal, 17: Magazine, 18: Ticket, 19: Split,
                 20: Cinema, 21: Spotlight, 22: Wall, 23: Vertical,
                 24: Glass, 25: Bento, 26: Gradient, 27: Type,
                 28: Timeline, 29: Pip, 30: Palette, 31: Fold,
                 32: Library, 33: LibraryCenter, 34: LibraryDouble, 35: LibraryFrame}

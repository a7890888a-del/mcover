"""重新生成受影响风格的示例缩略图（吉卜力官网场面写真，去掉播放键）。"""
import shutil
import tempfile
import urllib.request
from io import BytesIO
from pathlib import Path

from PIL import Image

from mcover.fonts import title_fonts
from mcover.style.catalog import style_info
from mcover.style.covers import _accent_and_tint, design_for
from mcover.style.faces import DETECT_SIZE
from mcover.style.framing import load_pictures

ART = Path(tempfile.gettempdir()) / "mcg-preview-art"
GALLERY = "https://www.ghibli.jp/gallery/{}.jpg"
TITLES = {1: ("动漫", "Anime"), 2: ("电影", "Movies"), 4: ("剧场版", "Theatrical"),
          6: ("收藏", "Favorites"), 7: ("电影", "Movies"),
          13: ("霓虹", "NEON"), 14: ("胶片", "FILM"), 15: ("构成", "FORM"),
          16: ("极简", "MINIMAL"), 17: ("杂志", "MAGAZINE"), 18: ("票根", "TICKET"), 19: ("分屏", "SPLIT"),
          20: ("影院", "CINEMA"), 21: ("聚光", "SPOTLIGHT"), 22: ("海报墙", "WALL"), 23: ("竖排", "VERTICAL"),
          24: ("毛玻璃", "GLASS"), 25: ("便当盒", "BENTO"), 26: ("渐变", "GRADIENT"), 27: ("大字", "TYPE"),
          28: ("时间轴", "TIMELINE"), 29: ("画中画", "PIP"), 30: ("色卡", "PALETTE"), 31: ("折页", "FOLD"),
          32: ("电影", "Movies"), 33: ("动漫", "Anime"), 34: ("华语电影", "Chinese Movies"),
          35: ("纪录片", "Documentaries")}
STYLE_ART = {
    1: ["mononoke048", "chihiro020", "howl049", "majo011", "totoro036", "ponyo049"],
    2: ["laputa036", "chihiro043", "howl048", "totoro041", "mononoke010", "chihiro032"],
    4: ["howl044", "chihiro045", "majo024", "mononoke033", "totoro036", "laputa004"],
    6: ["chihiro042", "totoro029", "howl049", "mononoke048", "majo011", "ponyo005"],
    7: ["howl049", "chihiro043", "totoro041", "mononoke010", "majo038", "ponyo049"],
    13: ["chihiro020", "howl049", "totoro036", "majo011"],
    14: ["howl044", "chihiro045", "majo024"],
    15: ["chihiro043", "totoro041", "mononoke010", "ponyo049"],
    16: ["chihiro020", "totoro041", "majo011"],
    17: ["howl048", "chihiro043", "mononoke010"],
    18: ["totoro036", "ponyo049", "laputa038"],
    19: ["howl044", "majo024", "chihiro045"],
    20: ["howl044", "chihiro020", "totoro036", "majo011", "laputa038", "ponyo049"],
    21: ["howl049", "chihiro043", "mononoke010"],
    22: ["chihiro020", "howl044", "totoro036", "majo011", "laputa038", "ponyo049", "chihiro043", "mononoke010"],
    23: ["totoro041", "chihiro045", "howl048"],
    24: ["howl049", "chihiro043", "majo024"],
    25: ["chihiro020", "totoro036", "howl044", "majo011"],
    26: ["ponyo049", "chihiro045", "mononoke010"],
    27: ["howl044", "chihiro020", "totoro036", "majo011", "laputa038"],
    28: ["chihiro020", "howl049", "totoro036", "majo011", "laputa038"],
    29: ["howl044", "chihiro045", "mononoke010"],
    30: ["ponyo049", "chihiro043", "majo024"],
    31: ["howl048", "totoro041", "chihiro045"],
    32: ["chihiro020", "howl044", "totoro036", "majo011", "laputa038", "ponyo049"],
    33: ["chihiro045", "howl049", "totoro029", "majo024", "mononoke010"],
    34: ["chihiro020", "howl044", "totoro036", "majo011", "laputa038", "ponyo049",
         "chihiro043", "mononoke010", "howl048", "totoro041"],
    35: ["howl049", "chihiro043", "totoro041", "mononoke010", "majo038"],
}
SIZE = (480, 270)
FPS = 12
SECONDS = 10


def fetch(name):
    ART.mkdir(parents=True, exist_ok=True)
    path = ART / f"{name}.jpg"
    if not path.exists():
        request = urllib.request.Request(GALLERY.format(name), headers={"User-Agent": "mcover-preview"})
        with urllib.request.urlopen(request, timeout=60) as response:
            with Image.open(BytesIO(response.read())) as image:
                image.convert("RGB").save(path, quality=92)
    return path


def render(index):
    info = style_info(index)
    title = TITLES[index]
    folder = Path(tempfile.mkdtemp(prefix=f"mcg_{index}_"))
    try:
        for position, name in enumerate(STYLE_ART[index], 1):
            shutil.copyfile(fetch(name), folder / f"{position}.jpg")
        images = load_pictures(folder, max(info.slots, 6), max(int(max(SIZE) * 1.6), DETECT_SIZE))
        accent, tint = _accent_and_tint(images[0].main.image, info, None)
        fonts = title_fonts(info, *title)
        cover = design_for(index)(SIZE, images, title, fonts, info.type, accent, tint,
                                  50, 0.8, True)
        total = FPS * SECONDS
        frames = []
        for step in range(total):
            frames.append(cover.frame(step / float(total)).convert("RGB"))
        target = Path("static/examples") / f"style_{index}.webp"
        frames[0].save(target, save_all=True, append_images=frames[1:],
                       duration=int(1000 / FPS), loop=0, quality=68, method=4)
        print(index, info.name, target, target.stat().st_size // 1024, "KB", len(frames), "frames")
    finally:
        shutil.rmtree(folder, ignore_errors=True)


if __name__ == "__main__":
    import sys
    indexes = [int(value) for value in sys.argv[1:]] or [1, 2, 4, 6, 7]
    for index in indexes:
        render(index)

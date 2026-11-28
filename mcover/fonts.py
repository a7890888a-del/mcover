"""字体解析：standalone 版只用仓库自带的本地字体，不联网下载。"""
import os
from pathlib import Path

from PIL import ImageFont

from mcover.log import logger
from mcover.style.catalog import StyleInfo
from mcover.style.typography import is_cjk_text

FONT_FILES = {
    "glowbold": "glowbold.otf",
    "glowheavy": "glowheavy.otf",
    "glowcond": "glowcond.otf",
    "serifblack": "serifblack.otf",
    "notoblack": "notoblack.otf",
    "notolight": "notolight.otf",
    "smiley": "smiley.ttf",
    "pangmen": "pangmen.ttf",
    "interbold": "interbold.ttf",
    "interblack": "interblack.ttf",
    "intersemi": "intersemi.ttf",
    "anton": "anton.ttf",
    "dmserif": "dmserif.ttf",
    "poppinsxb": "poppinsxb.ttf",
    "poppinssemi": "poppinssemi.ttf",
    "kronaone": "kronaone.ttf",
    "michroma": "michroma.ttf",
    "caveatbrush": "caveatbrush.ttf",
    "Melete": "Melete.otf",
    "notoserifbold": "NotoSerifSC-Bold.otf",
    "mashanzheng": "MaShanZheng-Regular.ttf",
    "zcoolhuangyou": "ZCOOLQingKeHuangYou-Regular.ttf",
    "zcoolkuaile": "ZCOOLKuaiLe-Regular.ttf",
    "zcoolxiaowei": "ZCOOLXiaoWei-Regular.ttf",
    "longcang": "LongCang-Regular.ttf",
    "zhimangxing": "ZhiMangXing-Regular.ttf",
    "wenkai": "LXGWWenKai-Regular.ttf",
}

FONT_DIR = Path(os.environ.get("FONT_DIR") or (Path(__file__).resolve().parent.parent / "fonts"))
FONT_LABELS = {
    "glowbold": "辉光粗体",
    "glowheavy": "辉光特粗",
    "glowcond": "辉光窄体",
    "serifblack": "黑宋",
    "notoblack": "Noto 黑体",
    "notolight": "Noto 细体",
    "smiley": "得意黑",
    "pangmen": "庞门正道标题体",
    "interbold": "Inter Bold",
    "interblack": "Inter Black",
    "intersemi": "Inter SemiBold",
    "anton": "Anton",
    "dmserif": "DM Serif",
    "poppinsxb": "Poppins ExtraBold",
    "poppinssemi": "Poppins SemiBold",
    "kronaone": "Krona One",
    "michroma": "Michroma",
    "caveatbrush": "Caveat Brush",
    "Melete": "Melete",
    "notoserifbold": "思源宋体粗",
    "mashanzheng": "马善政毛笔",
    "zcoolhuangyou": "站酷庆科黄油",
    "zcoolkuaile": "站酷快乐体 · 可爱",
    "zcoolxiaowei": "站酷小薇体",
    "longcang": "龙藏手写",
    "zhimangxing": "志莽行书",
    "wenkai": "霞鹜文楷 · 好看",
}
# 排序：中文可用的放前面
_CJK_ORDER = ["zcoolkuaile", "wenkai", "zcoolxiaowei", "glowbold", "glowheavy", "glowcond",
              "serifblack", "notoblack", "notolight", "notoserifbold", "smiley", "pangmen",
              "mashanzheng", "longcang", "zhimangxing", "zcoolhuangyou"]
WIDEST_FONT = "glowbold"


def available_fonts():
    """列出 PIL 能加载的本地字体，附中文可用标记。"""
    result = []
    for key, filename in FONT_FILES.items():
        path = FONT_DIR / filename
        if not path.is_file():
            continue
        try:
            ImageFont.truetype(str(path), 24)
        except Exception:
            continue
        result.append({
            "key": key,
            "label": FONT_LABELS.get(key, key),
            "cjk": font_supports_text(path, "中文测试"),
        })
    result.sort(key=lambda item: (_CJK_ORDER.index(item["key"]) if item["key"] in _CJK_ORDER else 99,
                                  item["label"]))
    return result


def resolve_font(name):
    """字体名或绝对路径 → 实际文件路径；找不到返回 None。"""
    if not name:
        return None
    path = Path(name)
    if path.is_absolute() and path.is_file():
        return str(path)
    filename = FONT_FILES.get(name)
    if not filename:
        return None
    candidate = FONT_DIR / filename
    return str(candidate) if candidate.is_file() else None


def _missing_key(font):
    missing = font.getmask("\U0010FFFF")
    return missing.size, bytes(missing)


def _char_supported(font, char, missing_key):
    try:
        mask = font.getmask(char)
        return (mask.size, bytes(mask)) != missing_key
    except Exception:
        return True


def font_supports_text(font_path, text):
    """字体缺字时 PIL 会画 .notdef 方框。检查所有非 ASCII 字符（CJK、符号、emoji）。"""
    characters = [char for char in str(text or "") if ord(char) > 0x7F][:24]
    if not characters:
        return True
    try:
        font = ImageFont.truetype(str(font_path), 48)
        missing_key = _missing_key(font)
        return not any(not _char_supported(font, char, missing_key) for char in characters)
    except Exception as error:
        logger.debug(f"检查字体字符集失败 {font_path}: {error}")
        return True


def clean_text(font_path, text):
    """去掉字体画不出来的字符（emoji、罕见符号、变体选择符），避免出现方框。"""
    text = str(text or "")
    try:
        font = ImageFont.truetype(str(font_path), 48)
        missing_key = _missing_key(font)
    except Exception:
        return text
    kept = []
    for char in text:
        code = ord(char)
        if char in "\n\r\t":
            kept.append(" ")
            continue
        if code < 0x20 or 0xFE00 <= code <= 0xFE0F or code == 0x200D or code == 0x200B:
            continue
        if code <= 0x7F or _char_supported(font, char, missing_key):
            kept.append(char)
    cleaned = "".join(kept)
    cleaned = " ".join(cleaned.split())
    if cleaned != text.strip():
        logger.info(f"标题里有字体不支持的字符，已清理：{text!r} → {cleaned!r}")
    return cleaned


def _first_supporting(candidates, text):
    for name in candidates:
        path = resolve_font(name)
        if path and font_supports_text(path, text):
            return path
    return None


def title_fonts(info: StyleInfo, main_text, sub_text, main_preset=None, sub_preset=None):
    """返回 (主标题字体路径, 副标题字体路径)，全失败时返回 None。"""
    spec = info.type
    main_choice = main_preset or (spec.main_font if is_cjk_text(main_text) else spec.main_font_latin)
    sub_choice = sub_preset or spec.sub_font
    main_font = resolve_font(main_choice)
    sub_font = resolve_font(sub_choice)
    if not main_font or not sub_font:
        logger.warning(f"字体缺失：main={main_choice} sub={sub_choice}")
        return None
    if not font_supports_text(main_font, main_text):
        logger.info(f"主标题字体不支持「{main_text}」，改用其他字体")
        main_font = (_first_supporting([sub_choice, spec.main_font, WIDEST_FONT, "notoblack"], main_text)
                     or main_font)
    if not font_supports_text(sub_font, sub_text):
        logger.info(f"副标题字体不支持「{sub_text}」，改用其他字体")
        sub_font = (_first_supporting([main_choice, spec.main_font, WIDEST_FONT, "notoblack"], sub_text)
                    or sub_font)
    return main_font, sub_font

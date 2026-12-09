"""
风格清单。每款风格都是背景构图和文字排版的整体设计，文字规格写在这里，构图在 covers.py。

字号、间距都以 1080p 为基准；字距是字号的倍数，可以为负。设置页里填写的值会逐项覆盖这里的值，
留空就跟随风格。这个模块不依赖 PIL 和 MoviePilot，设置页也能直接读取。

排版的原则：标题用清爽的 Bold，字距略收，留出画面；副标题小而清楚，保留原有大小写，不再拉开字距。
副标题在 1080p 下不小于 56，缩到 400×225 的动图也能看清。
"""
from dataclasses import dataclass, replace
from typing import Optional, Tuple

MINT = (88, 221, 163)


@dataclass(frozen=True)
class TypeSpec:
    main_font: str
    main_font_latin: str
    sub_font: str
    main_size: float
    sub_size: float
    # 主标题字距：中文、纯西文标题分开设置
    main_tracking: float = 0.0
    main_tracking_latin: float = 0.0
    sub_tracking: float = 0.01
    # 主副标题间距
    spacing: float = 30.0
    # 主标题折行时的行高
    line_height: float = 1.08
    # 副标题折行时的额外行距
    sub_line_gap: float = 12.0
    offset_y: float = 0.0
    main_upper: bool = False
    sub_upper: bool = False


@dataclass(frozen=True)
class StyleInfo:
    index: int
    name: str
    desc: str
    motion: str
    # 一屏同时展示的图片数量，也是静态封面需要的素材数
    slots: int
    # 这款构图完整展示竖版海报（否则优先横版背景图，避免切开海报上的片名）
    poster: bool
    # 点缀色；None 表示从每张海报取色
    accent: Optional[Tuple[int, int, int]]
    type: TypeSpec
    # 这款风格自带的展示字体，和标题字体无关
    display: Optional[str] = None


STYLE_CATALOG = [
    StyleInfo(
        1, "序幕", "满屏竖幅画廊，一幅展开，标题和标签落在展开的画面里", "画幅舒展换位，标题淡出再升起", 6, False, MINT,
        TypeSpec("glowbold", "interbold", "intersemi", 192, 60,
                 main_tracking=0.01, main_tracking_latin=-0.02, spacing=34),
    ),
    StyleInfo(
        2, "巨幕", "满幅大图配粗宋体片名，角落的玻璃小窗预告下一张", "镜头推近叠化，小窗上滑换片", 4, False, MINT,
        TypeSpec("serifblack", "dmserif", "intersemi", 240, 60,
                 main_tracking=0.03, main_tracking_latin=-0.005, spacing=40),
    ),
    StyleInfo(
        3, "404", "黑底上巨大的 404 透出一整幅图，主副标题清楚地写在下面", "一阵信号不良的闪烁后变成完整大图，再闪回下一张的 404", 4, False, MINT,
        TypeSpec("glowbold", "interbold", "intersemi", 150, 58,
                 main_tracking=0.02, main_tracking_latin=-0.02, sub_tracking=0.04, spacing=22),
        display="interblack",
    ),
    StyleInfo(
        4, "预告", "右侧平行四边形的大图，左下角一排同样斜度的细刻度和编号", "斜切成条错开滑入，刻度点亮下一根", 4, False, MINT,
        TypeSpec("glowbold", "interbold", "intersemi", 250, 60,
                 main_tracking=0.01, main_tracking_latin=-0.02, spacing=38),
    ),
    StyleInfo(
        5, "环幕", "站在弧形巨幕中间，两侧画面朝你包过来，标题居中", "整圈弧幕平稳转动", 6, False, MINT,
        TypeSpec("glowheavy", "interblack", "intersemi", 214, 60,
                 main_tracking=0.02, main_tracking_latin=-0.025, spacing=30),
    ),
    StyleInfo(
        6, "景深", "大卡后面层层后退的卡片，标题落在最前面一张上", "前卡飞向镜头，后卡依次上前", 5, False, MINT,
        TypeSpec("glowbold", "interbold", "intersemi", 186, 60,
                 main_tracking=0.01, main_tracking_latin=-0.02, spacing=30),
    ),
    StyleInfo(
        7, "详情", "虚化背景上的预告大卡，右侧标题和播放键，下方露出同系列", "缩略图放大成主卡，其余左移补位", 6, False, MINT,
        TypeSpec("glowbold", "interbold", "intersemi", 186, 60,
                 main_tracking=0.01, main_tracking_latin=-0.02, spacing=30),
    ),
    StyleInfo(
        8, "扇面", "海报沿大圆弧排成扇形，粗宋体标题居中在上方", "扇面转动一格，带一点回弹", 8, True, MINT,
        TypeSpec("serifblack", "dmserif", "intersemi", 196, 58,
                 main_tracking=0.03, main_tracking_latin=-0.005, spacing=18),
    ),
    # 海报系列：完整展示竖版海报；None 表示逐张取色。
    StyleInfo(
        9, "百叶", "海报三色调印在立体百叶窗上，片名在左，完整海报在右", "整幅画面像百叶窗一样逐条翻面", 3, True, None,
        TypeSpec("glowheavy", "interblack", "intersemi", 220, 56,
                 main_tracking=0.02, main_tracking_latin=-0.025, sub_tracking=0.16, spacing=34, sub_upper=True),
    ),
    StyleInfo(
        10, "对开", "整幅海报在左，右边是取自海报的色块和片名，前后两张颜色不重样", "新海报从上往下切入，色块带着片名从下往上升起", 3, True, None,
        TypeSpec("glowheavy", "interblack", "intersemi", 256, 56,
                 main_tracking=0.02, main_tracking_latin=-0.025, sub_tracking=0.16, spacing=40, sub_upper=True),
    ),
    StyleInfo(
        11, "月洞", "深色墙上开一扇顶天的大拱龛，整幅海报装在卡纸里，片名刻在右侧墙上", "旧画顺着龛口滑上去，下一幅从下面推上来，墙的颜色跟着换", 3, True, None,
        TypeSpec("serifblack", "dmserif", "intersemi", 228, 56,
                 main_tracking=0.02, main_tracking_latin=-0.025, sub_tracking=0.16, spacing=32, sub_upper=True),
    ),
    StyleInfo(
        12, "展墙", "纸墙上一块说明板写着竖排片名，横杆上挂着一排大小不一的画", "整排挂画缓缓向左滑过，一幅接一幅从板后出来", 3, True, None,
        TypeSpec("serifblack", "dmserif", "intersemi", 236, 54,
                 main_tracking=0.02, main_tracking_latin=-0.025, sub_tracking=0.16, spacing=30, sub_upper=True),
    ),
    StyleInfo(
        13, "霓虹", "深色霓虹地面，左上标题，左边大图，右侧一列海报", "海报逐张替换：大图横向滑入，右列向上轮换", 4, False, MINT,
        TypeSpec("glowheavy", "interblack", "intersemi", 190, 56,
                 main_tracking=0.02, main_tracking_latin=-0.02, spacing=28),
    ),
    StyleInfo(
        14, "胶片", "米色纸底、黑色胶片带和齿孔，衬线片名与红色标记", "胶片带整体走片，一格一格换海报", 3, False, (190, 55, 45),
        TypeSpec("serifblack", "dmserif", "intersemi", 200, 54,
                 main_tracking=0.03, main_tracking_latin=-0.005, spacing=30),
    ),
    StyleInfo(
        15, "构成", "米色底、绿色圆与黑色斜带，底部一排竖版海报", "四张海报错开时间纵向替换", 4, True, MINT,
        TypeSpec("glowheavy", "interblack", "intersemi", 210, 54,
                 main_tracking=0.02, main_tracking_latin=-0.025, spacing=30),
    ),
    StyleInfo(
        16, "极简", "白纸细线，一大张海报和少量说明字，大量留白", "海报在框里缓缓上滑换下一张", 3, True, None,
        TypeSpec("notolight", "intersemi", "intersemi", 150, 40,
                 main_tracking=0.04, main_tracking_latin=0.02, sub_tracking=0.14, spacing=24),
    ),
    StyleInfo(
        17, "杂志", "纸面排版，左侧期号和大标题，右侧一张带白边的照片", "照片里横向滑入下一张", 3, True, (188, 58, 46),
        TypeSpec("serifblack", "dmserif", "intersemi", 200, 50,
                 main_tracking=0.02, main_tracking_latin=-0.02, sub_tracking=0.12, spacing=28),
    ),
    StyleInfo(
        18, "票根", "深色背景上的米色票根，左侧海报，右侧片名与条码", "海报纵向滑入换下一张", 3, False, (208, 168, 96),
        TypeSpec("glowheavy", "interbold", "intersemi", 150, 38,
                 main_tracking=0.02, main_tracking_latin=-0.02, spacing=22),
    ),
    StyleInfo(
        19, "分屏", "左半纯色块放标题，右半整幅海报", "右半海报横向滑入替换", 3, True, (240, 180, 70),
        TypeSpec("glowheavy", "interblack", "intersemi", 200, 50,
                 main_tracking=0.02, main_tracking_latin=-0.02, spacing=26),
    ),
    StyleInfo(
        20, "影院", "整幅虚化剧照压暗，左上大标题，底下一排海报", "整排海报左移换位", 6, False, (235, 200, 120),
        TypeSpec("glowbold", "interbold", "intersemi", 176, 44,
                 main_tracking=0.02, main_tracking_latin=-0.02, spacing=22),
    ),
    StyleInfo(
        21, "聚光", "黑底一束聚光，左边白边大海报，右边片名", "海报淡入淡出换下一张", 3, True, (232, 196, 128),
        TypeSpec("serifblack", "dmserif", "intersemi", 200, 48,
                 main_tracking=0.02, main_tracking_latin=-0.02, spacing=26),
    ),
    StyleInfo(
        22, "海报墙", "深色墙面上 4×2 张海报，左上小标题", "八张海报错开时间纵向替换", 8, True, (120, 200, 255),
        TypeSpec("glowbold", "interbold", "intersemi", 132, 36,
                 main_tracking=0.02, main_tracking_latin=-0.02, spacing=18),
    ),
    StyleInfo(
        23, "竖排", "米色纸面上一列竖排片名，右侧一张带白边的海报", "海报向上滑换", 3, True, (176, 56, 44),
        TypeSpec("serifblack", "dmserif", "intersemi", 150, 40,
                 main_tracking=0.02, main_tracking_latin=-0.02, spacing=22),
    ),
    StyleInfo(
        24, "毛玻璃", "彩色网格渐变底，左边大海报，右边磨砂玻璃卡片", "海报在玻璃卡旁向上滑换", 3, True, (150, 130, 255),
        TypeSpec("glowbold", "interbold", "intersemi", 176, 44,
                 main_tracking=0.02, main_tracking_latin=-0.02, spacing=24),
    ),
    StyleInfo(
        25, "便当盒", "浅灰底上一组圆角卡片：左边大图，右上标题块，右下两格小图", "主图横向滑换，小图错开轮换", 4, False, (88, 221, 163),
        TypeSpec("glowbold", "interbold", "intersemi", 140, 36,
                 main_tracking=0.02, main_tracking_latin=-0.02, spacing=20),
    ),
    StyleInfo(
        26, "渐变", "高饱和渐变底，右边圆角大海报，左边白色粗标题", "海报纵向滑换", 3, True, (255, 108, 92),
        TypeSpec("glowheavy", "interblack", "intersemi", 210, 50,
                 main_tracking=0.02, main_tracking_latin=-0.02, spacing=26),
    ),
    StyleInfo(
        27, "大字", "黑底超大标题，右下角一排海报", "整排海报左移换位", 5, False, (255, 92, 70),
        TypeSpec("glowheavy", "interblack", "intersemi", 200, 46,
                 main_tracking=0.02, main_tracking_latin=-0.02, spacing=24),
    ),
    StyleInfo(
        28, "时间轴", "深色底一条时间轴，五张海报挂在轴上方", "整排海报左移换位", 5, False, (120, 200, 255),
        TypeSpec("glowbold", "interbold", "intersemi", 160, 40,
                 main_tracking=0.02, main_tracking_latin=-0.02, spacing=22),
    ),
    StyleInfo(
        29, "画中画", "虚化背景上一张大图，右上角叠一张小图", "大图横向滑换，小图预告下一张", 3, True, (250, 210, 120),
        TypeSpec("glowheavy", "interblack", "intersemi", 170, 42,
                 main_tracking=0.02, main_tracking_latin=-0.02, spacing=24),
    ),
    StyleInfo(
        30, "色卡", "海报主色拉成整幅竖色条，右边白边海报", "海报纵向滑换", 3, True, (200, 170, 120),
        TypeSpec("glowbold", "interbold", "intersemi", 176, 42,
                 main_tracking=0.02, main_tracking_latin=-0.02, spacing=24),
    ),
    StyleInfo(
        31, "折页", "海报切成四条竖幅，像折屏一样错落", "四条竖幅上下错开滑动换图", 3, True, (230, 190, 120),
        TypeSpec("serifblack", "dmserif", "intersemi", 190, 46,
                 main_tracking=0.02, main_tracking_latin=-0.02, spacing=24),
    ),
    StyleInfo(
        32, "库卡", "虚化剧照压暗 + 细雪，左上中文标题和英文小字，底下一排海报", "海报整排左移，细雪缓缓落下", 6, False, (240, 200, 120),
        TypeSpec("glowbold", "interbold", "intersemi", 168, 38,
                 main_tracking=0.02, main_tracking_latin=-0.02, spacing=20),
    ),
    StyleInfo(
        33, "库卡·居中", "同库卡，标题居中，海报一排五张", "海报整排左移，细雪落下", 5, False, (240, 200, 120),
        TypeSpec("glowbold", "interbold", "intersemi", 168, 38,
                 main_tracking=0.02, main_tracking_latin=-0.02, spacing=20),
    ),
    StyleInfo(
        34, "库卡·双排", "虚化剧照压暗 + 细雪，左上标题，两排海报", "海报两排整体左移，细雪落下", 10, False, (240, 200, 120),
        TypeSpec("glowbold", "interbold", "intersemi", 150, 34,
                 main_tracking=0.02, main_tracking_latin=-0.02, spacing=18),
    ),
    StyleInfo(
        35, "库卡·白边", "虚化剧照压暗 + 细雪，一排带白边的海报", "海报整排左移，细雪落下", 5, False, (240, 200, 120),
        TypeSpec("glowbold", "interbold", "intersemi", 168, 38,
                 main_tracking=0.02, main_tracking_latin=-0.02, spacing=20),
    ),
]
STYLE_COUNT = len(STYLE_CATALOG)


def style_info(index: int) -> StyleInfo:
    return next((item for item in STYLE_CATALOG if item.index == index), STYLE_CATALOG[0])


def apply_overrides(spec: TypeSpec, main_size: Optional[float] = None, sub_size: Optional[float] = None,
                    scale: float = 1.0, offset_y: Optional[float] = None, spacing: Optional[float] = None,
                    sub_line_gap: Optional[float] = None, main_tracking: Optional[float] = None,
                    sub_tracking: Optional[float] = None) -> TypeSpec:
    """用设置页填写的值覆盖风格的文字规格，None 表示跟随风格。"""
    scale = scale if scale and scale > 0 else 1.0
    changes = {
        "main_size": (spec.main_size if main_size is None else main_size) * scale,
        "sub_size": (spec.sub_size if sub_size is None else sub_size) * scale,
        "spacing": (spec.spacing if spacing is None else spacing) * scale,
        "sub_line_gap": (spec.sub_line_gap if sub_line_gap is None else sub_line_gap) * scale,
    }
    if offset_y is not None:
        changes["offset_y"] = offset_y
    if main_tracking is not None:
        changes["main_tracking"] = main_tracking
        changes["main_tracking_latin"] = main_tracking
    if sub_tracking is not None:
        changes["sub_tracking"] = sub_tracking
    return replace(spec, **changes)

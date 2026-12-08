"""
动态封面工坊 · 独立 Web 版

把 MoviePilot 插件的渲染内核（style/* 纯 PIL 构图）剥出来，做成本地 HTTP 服务：
上传海报/背景图 → 选风格 → 直接得到 JPEG / GIF 封面；也可以接 Emby / Jellyfin，
从媒体库拉素材生成并直接写回库封面。
"""
import base64
import io
import json
import os
import shutil
import tempfile
import threading
import uuid
import time
from pathlib import Path
from typing import Dict, List, Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from PIL import Image, ImageDraw, ImageFont, ImageOps

from mcover import emby
from mcover.fonts import available_fonts, clean_text, resolve_font, title_fonts
from mcover.log import logger
from mcover.style.catalog import STYLE_CATALOG, apply_overrides, style_info
from mcover.style.covers import create_cover

ROOT = Path(__file__).resolve().parent.parent
STATIC_DIR = ROOT / "static"
DATA_DIR = Path(os.environ.get("MCOVER_DATA") or (ROOT / "data"))
SCHEDULE_FILE = DATA_DIR / "schedule.json"
MAX_POSTERS = 16
MAX_IMAGE_BYTES = 24 * 1024 * 1024

app = FastAPI(title="动态封面工坊 · 独立版", version="1.3.3")
_slots = threading.Semaphore(2)


class RenderParams(BaseModel):
    title: str = "我的影视库"
    subtitle: str = ""
    style: int = 1
    animated: bool = False
    width: int = 1920
    height: int = 1080
    duration: float = 12
    fps: int = 15
    colors: str = "medium"
    accent: str = "auto"
    accent_color: Optional[str] = None
    main_font: Optional[str] = None
    sub_font: Optional[str] = None
    pick_mode: str = "recent"
    overrides: Dict[str, float] = Field(default_factory=dict)


class GenerateRequest(RenderParams):
    posters: List[str] = Field(default_factory=list)
    backdrops: List[str] = Field(default_factory=list)


class EmbyConnect(BaseModel):
    url: str
    api_key: str


class EmbyLoginRequest(BaseModel):
    url: str
    username: str
    password: str = ""
    device_id: str = "mcover-web"


class EmbyGenerateRequest(RenderParams, EmbyConnect):
    library_id: str
    library_name: str = ""
    upload: bool = True


class ScheduleRequest(RenderParams, EmbyConnect):
    enabled: bool = False
    interval_hours: float = 24


class ApplyAllRequest(RenderParams, EmbyConnect):
    library_ids: List[str] = Field(default_factory=list)
    upload: bool = True


def _decode_image(data: str) -> Image.Image:
    if not isinstance(data, str) or not data:
        raise HTTPException(400, "空的图片数据")
    payload = data.split(",", 1)[1] if data.startswith("data:") and "," in data else data
    try:
        raw = base64.b64decode(payload, validate=True)
    except Exception:
        raise HTTPException(400, "图片 base64 解码失败")
    if len(raw) > MAX_IMAGE_BYTES:
        raise HTTPException(413, "单张图片超过 24MB")
    try:
        image = Image.open(io.BytesIO(raw))
        image.load()
        return ImageOps.exif_transpose(image).convert("RGB")
    except Exception as error:
        raise HTTPException(400, f"无法识别图片：{error}")


def _trim_black(image: Image.Image) -> Image.Image:
    """裁掉图片边缘成片的纯黑边（有些背景图自带宽银幕黑边）。只处理亮度低且没有变化的连续行列。"""
    import numpy as np
    gray = np.asarray(image.convert("L"), dtype=np.float32)
    if gray.ndim != 2 or gray.size < 4096:
        return image

    def black_runs(mean, std):
        mask = (mean < 8.0) & (std < 8.0)
        top = 0
        while top < len(mask) and mask[top]:
            top += 1
        bottom = len(mask)
        while bottom > 0 and mask[bottom - 1]:
            bottom -= 1
        return top, bottom

    top, bottom = black_runs(gray.mean(axis=1), gray.std(axis=1))
    left, right = black_runs(gray.mean(axis=0), gray.std(axis=0))
    height, width = gray.shape
    if bottom - top < 32 or right - left < 32:
        return image
    if top == 0 and bottom == height and left == 0 and right == width:
        return image
    return image.crop((left, top, right, bottom))


def _save_slot(image: Image.Image, path: Path):
    limit = 3200
    image = _trim_black(image)
    if max(image.size) > limit:
        image.thumbnail((limit, limit), Image.Resampling.LANCZOS)
    image.save(path, "JPEG", quality=94, subsampling=0)


def _save_raw(data: bytes, path: Path):
    try:
        image = Image.open(io.BytesIO(data))
        image.load()
        _save_slot(image.convert("RGB"), path)
        image.close()
    except Exception as error:
        raise HTTPException(502, f"素材图片无法读取：{error}")


def _number(overrides: Dict[str, float], key: str) -> Optional[float]:
    value = overrides.get(key)
    if value is None or value == "":
        return None
    return float(value)


def _build_spec(info, overrides: Dict[str, float]):
    def percent(key):
        value = _number(overrides, key)
        return None if value is None else value / 100.0

    return apply_overrides(
        info.type,
        main_size=_number(overrides, "main_size"),
        sub_size=_number(overrides, "sub_size"),
        scale=_number(overrides, "scale") or 1.0,
        offset_y=_number(overrides, "offset_y"),
        spacing=_number(overrides, "spacing"),
        sub_line_gap=_number(overrides, "sub_line_gap"),
        main_tracking=percent("main_tracking"),
        sub_tracking=percent("sub_tracking"),
    )


def _validate(params: RenderParams):
    if params.style not in {item.index for item in STYLE_CATALOG}:
        raise HTTPException(400, f"风格编号必须在 1-{len(STYLE_CATALOG)}")
    if not (64 <= params.width <= 4096 and 64 <= params.height <= 4096):
        raise HTTPException(400, "分辨率超出范围 64-4096")


def _render(work: Path, params: RenderParams, started: float, stop_event=None):
    """work 里已经放好 N.jpg / N.alt.jpg，返回生成结果。"""
    info = style_info(params.style)
    fonts = title_fonts(info, params.title, params.subtitle, params.main_font, params.sub_font)
    if not fonts:
        raise HTTPException(500, "字体文件缺失，检查 fonts/ 目录")

    main_text = clean_text(fonts[0], params.title)
    sub_text = clean_text(fonts[1], params.subtitle)
    display_font = resolve_font(info.display) if info.display else None
    animated = bool(params.animated)
    note = ""
    if animated and not shutil.which("ffmpeg"):
        animated = False
        note = "服务器未安装 ffmpeg，已改为输出静态封面"

    spec = _build_spec(info, params.overrides or {})
    mode = "custom" if params.accent == "custom" else params.accent if params.accent in ("auto", "image") else "auto"

    logger.info(f"生成 风格={info.name} 标题={params.title!r} 画布={params.width}x{params.height} "
                f"动图={animated} 素材={len(list(work.glob('*.jpg')))}")
    encoded = create_cover(
        params.style, animated, work, (main_text, sub_text), fonts, spec,
        (int(params.width), int(params.height)),
        image_count=0,
        blur_size=50,
        color_ratio=0.8,
        bg_color_config={"mode": mode, "custom_color": params.accent_color},
        animation_duration=max(2.0, min(30.0, float(params.duration))),
        animation_fps=max(5, min(30, int(params.fps))),
        animation_reduce_colors=params.colors if params.colors in ("off", "medium", "strong") else "medium",
        display_font=display_font,
        stop_event=stop_event,
    )
    if not encoded:
        raise HTTPException(500, "生成失败，检查素材是否可读、标题是否为空")

    mime = "image/gif" if animated else "image/jpeg"
    logger.info(f"完成 风格={info.name} 用时={time.time() - started:.1f}s 大小={len(encoded) / 1024:.0f}KB")
    return {
        "data": encoded,
        "mime": mime,
        "style": info.name,
        "animated": animated,
        "elapsed": round(time.time() - started, 2),
        "note": note,
    }


@app.get("/")
def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/styles")
def styles():
    result = []
    for item in STYLE_CATALOG:
        thumb = STATIC_DIR / "examples" / f"style_{item.index}.webp"
        result.append({
            "index": item.index,
            "name": item.name,
            "desc": item.desc,
            "slots": item.slots,
            "poster": item.poster,
            "motion": item.motion,
            "accent": list(item.accent) if item.accent else None,
            "thumb": f"/static/examples/style_{item.index}.webp?v=123" if thumb.exists() else "",
        })
    return {"styles": result}


@app.get("/api/fonts")
def font_list():
    return {"fonts": available_fonts()}


@app.get("/api/font-preview")
def font_preview(style: int = 1, main_font: str = "", sub_font: str = "",
                 text: str = "我的影视库", subtitle: str = "", scale: float = 1.0):
    info = style_info(style)
    text = (text or "我的影视库").strip()[:40] or "我的影视库"
    subtitle = (subtitle or "").strip()[:60]
    fonts = title_fonts(info, text, subtitle, main_font or None, sub_font or None)
    if not fonts:
        raise HTTPException(500, "字体不可用")
    main = clean_text(fonts[0], text) or " "
    sub = clean_text(fonts[1], subtitle)

    scale = max(0.6, min(1.8, float(scale or 1.0)))
    width, height = 720, 200
    image = Image.new("RGB", (width, height), (20, 23, 27))
    draw = ImageDraw.Draw(image)
    size = int(64 * scale)
    font = ImageFont.truetype(fonts[0], size)
    while draw.textlength(main, font=font) > width - 60 and size > 18:
        size -= 2
        font = ImageFont.truetype(fonts[0], size)
    draw.text((30, 26), main, font=font, fill=(233, 237, 241))
    if sub:
        sub_size = int(30 * scale)
        sub_font_obj = ImageFont.truetype(fonts[1], sub_size)
        while draw.textlength(sub, font=sub_font_obj) > width - 60 and sub_size > 14:
            sub_size -= 1
            sub_font_obj = ImageFont.truetype(fonts[1], sub_size)
        draw.text((30, 130), sub, font=sub_font_obj, fill=(139, 148, 158))

    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return Response(buffer.getvalue(), media_type="image/png",
                    headers={"Cache-Control": "public, max-age=600"})


@app.get("/api/health")
def health():
    return {"ok": True, "ffmpeg": bool(shutil.which("ffmpeg")), "styles": len(STYLE_CATALOG)}


@app.post("/api/generate")
def generate(req: GenerateRequest):
    _validate(req)
    if not req.posters:
        raise HTTPException(400, "至少上传一张海报")
    if len(req.posters) > MAX_POSTERS or len(req.backdrops) > MAX_POSTERS:
        raise HTTPException(400, f"图片最多 {MAX_POSTERS} 张")

    started = time.time()
    with _slots:
        with tempfile.TemporaryDirectory(prefix="mcover_") as temp_dir:
            work = Path(temp_dir)
            for position, data in enumerate(req.posters, start=1):
                _save_slot(_decode_image(data), work / f"{position}.jpg")
            for position, data in enumerate(req.backdrops, start=1):
                _save_slot(_decode_image(data), work / f"{position}.alt.jpg")
            result = _render(work, req, started)

    return {"ok": True, **result}


@app.post("/api/emby/login")
def emby_login(req: EmbyLoginRequest):
    try:
        token, user = emby.authenticate(req.url, req.username, req.password, req.device_id)
    except emby.EmbyError as error:
        raise HTTPException(error.status or 502, str(error))
    return {"ok": True, "access_token": token, "user": user}


@app.post("/api/emby/libraries")
def emby_libraries(req: EmbyConnect):
    try:
        libraries = emby.list_libraries(req.url, req.api_key)
    except emby.EmbyError as error:
        raise HTTPException(error.status or 502, str(error))
    return {"ok": True, "libraries": libraries}


def _generate_for_library(url, api_key, library_id, library_name, params: RenderParams,
                          upload, force_library_title=False, stop_event=None):
    """拉一个媒体库的素材 → 渲染 → 可选上传。供单库和批量共用。"""
    info = style_info(params.style)
    started = time.time()
    title = library_name.strip() if force_library_title else params.title.strip()
    if not title:
        title = library_name.strip() or "我的影视库"
    local = params
    if title != params.title:
        try:
            local = params.model_copy(update={"title": title})
        except AttributeError:
            local = params.copy(update={"title": title})

    try:
        mode = params.pick_mode if params.pick_mode in emby.PICK_MODES else "recent"
        materials, total = emby.stage_library(url, api_key, library_id, info.slots, mode=mode)
    except emby.EmbyError as error:
        raise HTTPException(error.status or 502, str(error))

    with _slots:
        with tempfile.TemporaryDirectory(prefix="mcover_") as temp_dir:
            work = Path(temp_dir)
            for position, material in enumerate(materials, start=1):
                _save_raw(material["poster"], work / f"{position}.jpg")
                if material.get("backdrop"):
                    _save_raw(material["backdrop"], work / f"{position}.alt.jpg")
            result = _render(work, local, started, stop_event=stop_event)

    uploaded = False
    upload_status = None
    upload_error = ""
    if upload:
        content_type = "image/png" if result["animated"] else "image/jpeg"
        try:
            upload_status = emby.upload_cover(url, api_key, library_id,
                                              base64.b64decode(result["data"]), content_type)
            uploaded = True
        except emby.EmbyError as error:
            upload_error = str(error)
            logger.warning(f"封面上传失败：{error}")

    return {
        **result,
        "uploaded": uploaded,
        "upload_status": upload_status,
        "upload_error": upload_error,
        "library_items": total,
        "materials": [material["name"] for material in materials],
    }


@app.post("/api/emby/generate")
def emby_generate(req: EmbyGenerateRequest):
    _validate(req)
    result = _generate_for_library(req.url, req.api_key, req.library_id, req.library_name,
                                   req, req.upload)
    return {"ok": True, **result, "library_id": req.library_id}


# ---------------------------------------------------------------- 批量任务

_apply_lock = threading.Lock()
_jobs = {}
_jobs_lock = threading.Lock()
JOB_TTL = 3600


def _job_snapshot(job):
    return {
        "job_id": job["id"],
        "status": job["status"],
        "total": job["total"],
        "done": job["done"],
        "current": job["current"],
        "error": job.get("error", ""),
        "items": [dict(item) for item in job["items"]],
    }


def _apply_all_worker(job_id, req: ApplyAllRequest):
    try:
        libraries = emby.list_libraries(req.url, req.api_key)
        if req.library_ids:
            wanted = set(req.library_ids)
            libraries = [lib for lib in libraries if lib["id"] in wanted]
        if not libraries:
            raise emby.EmbyError("没有可处理的媒体库")
        with _jobs_lock:
            job = _jobs[job_id]
            job["total"] = len(libraries)
            job["items"] = [{"library": lib["name"], "id": lib["id"], "status": "pending",
                             "elapsed": 0, "error": ""} for lib in libraries]
            event = job.get("event")
        for index, lib in enumerate(libraries):
            with _jobs_lock:
                job = _jobs.get(job_id)
                if not job or job.get("cancel"):
                    break
                job["current"] = lib["name"]
                job["items"][index]["status"] = "running"
            try:
                result = _generate_for_library(req.url, req.api_key, lib["id"], lib["name"],
                                               req, req.upload, force_library_title=True,
                                               stop_event=event)
                with _jobs_lock:
                    _jobs[job_id]["items"][index].update(
                        status="done", elapsed=result["elapsed"],
                        uploaded=result["uploaded"], error=result.get("upload_error", ""))
            except Exception as error:
                detail = getattr(error, "detail", None) or str(error)
                cancelled = bool(event and event.is_set())
                with _jobs_lock:
                    _jobs[job_id]["items"][index].update(
                        status="cancelled" if cancelled else "failed",
                        error="" if cancelled else str(detail)[:200])
            with _jobs_lock:
                _jobs[job_id]["done"] = index + 1
        with _jobs_lock:
            job = _jobs.get(job_id)
            job["status"] = "cancelled" if job.get("cancel") else "done"
            job["current"] = ""
    except Exception as error:
        with _jobs_lock:
            job = _jobs.get(job_id)
            if job:
                job["status"] = "failed"
                job["error"] = str(getattr(error, "detail", error))[:300]
    finally:
        try:
            _apply_lock.release()
        except RuntimeError:
            pass


@app.post("/api/emby/apply-all")
def emby_apply_all(req: ApplyAllRequest):
    _validate(req)
    if not _apply_lock.acquire(blocking=False):
        raise HTTPException(409, "已有批量任务在跑，等它结束或取消")
    try:
        now = time.time()
        with _jobs_lock:
            for key in [k for k, v in _jobs.items() if now - v["created"] > JOB_TTL]:
                _jobs.pop(key, None)
            job_id = uuid.uuid4().hex[:12]
            _jobs[job_id] = {"id": job_id, "created": now, "status": "running", "total": 0,
                             "done": 0, "current": "", "error": "", "items": [], "cancel": False,
                             "event": threading.Event()}
        threading.Thread(target=_apply_all_worker, args=(job_id, req), daemon=True).start()
    except Exception:
        _apply_lock.release()
        raise
    return {"ok": True, "job_id": job_id}


@app.get("/api/emby/jobs/{job_id}")
def emby_job(job_id: str):
    with _jobs_lock:
        job = _jobs.get(job_id)
        if not job:
            raise HTTPException(404, "任务不存在或已过期")
        return {"ok": True, **_job_snapshot(job)}


@app.post("/api/emby/jobs/{job_id}/cancel")
def emby_job_cancel(job_id: str):
    with _jobs_lock:
        job = _jobs.get(job_id)
        if not job:
            raise HTTPException(404, "任务不存在或已过期")
        job["cancel"] = True
        event = job.get("event")
        if event is not None:
            event.set()
    return {"ok": True}


@app.post("/api/emby/upload")
def emby_upload(req: dict):
    """把已有的一张封面（base64）推到 Emby 某个条目/媒体库。"""
    try:
        url = str(req.get("url") or "")
        api_key = str(req.get("api_key") or "")
        item_id = str(req.get("item_id") or "")
        data = str(req.get("data") or "")
        mime = str(req.get("mime") or "image/jpeg")
    except Exception:
        raise HTTPException(400, "参数不完整")
    if not item_id or not data:
        raise HTTPException(400, "缺少 item_id 或图片数据")
    payload = base64.b64decode(data.split(",", 1)[-1])
    status = emby.upload_cover(url, api_key, item_id, payload, mime)
    return {"ok": True, "status": status}


# ---------------------------------------------------------------- 定时更新

_schedule_lock = threading.Lock()


def _load_schedule():
    try:
        if SCHEDULE_FILE.is_file():
            data = json.loads(SCHEDULE_FILE.read_text("utf-8"))
            return data if isinstance(data, dict) else {}
    except Exception as error:
        logger.warning(f"读取定时配置失败：{error}")
    return {}


def _save_schedule(cfg):
    with _schedule_lock:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        temporary = SCHEDULE_FILE.with_suffix(".tmp")
        temporary.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
        try:
            os.chmod(temporary, 0o600)
        except Exception:
            pass
        temporary.replace(SCHEDULE_FILE)


def _schedule_view():
    cfg = _load_schedule()
    job = _jobs.get(cfg.get("last_job_id") or "") or {}
    return {
        "enabled": bool(cfg.get("enabled")),
        "interval_hours": cfg.get("interval_hours", 24),
        "url": cfg.get("url", ""),
        "style": cfg.get("style", 2),
        "animated": cfg.get("animated", True),
        "width": cfg.get("width", 640),
        "height": cfg.get("height", 360),
        "main_font": cfg.get("main_font"),
        "sub_font": cfg.get("sub_font"),
        "pick_mode": cfg.get("pick_mode", "recent"),
        "overrides": cfg.get("overrides") or {},
        "api_key_set": bool(cfg.get("api_key")),
        "next_run": cfg.get("next_run"),
        "last_run": cfg.get("last_run"),
        "last_job_id": cfg.get("last_job_id"),
        "last_status": job.get("status") or cfg.get("last_status") or "",
        "last_done": job.get("done"),
        "last_total": job.get("total"),
    }


def _start_scheduled_job(cfg):
    req = ApplyAllRequest(
        url=cfg.get("url", ""), api_key=cfg.get("api_key", ""),
        style=int(cfg.get("style", 2)), animated=bool(cfg.get("animated", True)),
        width=int(cfg.get("width", 640)), height=int(cfg.get("height", 360)),
        duration=float(cfg.get("duration", 12) or 12), fps=int(cfg.get("fps", 15) or 15),
        main_font=cfg.get("main_font"), sub_font=cfg.get("sub_font"),
        pick_mode=cfg.get("pick_mode", "recent"),
        overrides=cfg.get("overrides") or {}, upload=True, library_ids=[],
    )
    result = emby_apply_all(req)
    job_id = result.get("job_id", "")
    cfg = _load_schedule()
    cfg.update(last_job_id=job_id, last_run=time.time(), last_status="running")
    if cfg.get("enabled"):
        cfg["next_run"] = cfg["last_run"] + float(cfg.get("interval_hours", 24)) * 3600
    _save_schedule(cfg)
    return job_id


@app.get("/api/schedule")
def schedule_status():
    return {"ok": True, **_schedule_view()}


@app.post("/api/schedule")
def schedule_save(req: ScheduleRequest):
    _validate(req)
    old = _load_schedule()
    api_key = (req.api_key or "").strip() or old.get("api_key", "")
    url = (req.url or "").strip()
    if req.enabled and not url:
        raise HTTPException(400, "启用定时任务需要填写 Emby 地址")
    if req.enabled and not api_key:
        raise HTTPException(400, "启用定时任务需要 API Key（服务端保存，账号密码的 token 会过期）")
    interval = max(0.02, min(24 * 30, float(req.interval_hours or 24)))
    now = time.time()
    last_run = old.get("last_run")
    next_run = None
    if req.enabled:
        next_run = (float(last_run) + interval * 3600) if last_run else (now + interval * 3600)
    cfg = {
        "enabled": bool(req.enabled), "interval_hours": interval, "url": url, "api_key": api_key,
        "style": req.style, "animated": req.animated, "width": req.width, "height": req.height,
        "duration": req.duration, "fps": req.fps, "main_font": req.main_font, "sub_font": req.sub_font,
        "pick_mode": req.pick_mode,
        "overrides": req.overrides or {}, "next_run": next_run, "last_run": last_run,
        "last_job_id": old.get("last_job_id"), "last_status": old.get("last_status", ""),
    }
    _save_schedule(cfg)
    logger.info(f"定时配置已保存：enabled={cfg['enabled']} 每 {interval} 小时")
    return {"ok": True, **_schedule_view()}


@app.post("/api/schedule/run")
def schedule_run_now():
    cfg = _load_schedule()
    if not cfg.get("url") or not cfg.get("api_key"):
        raise HTTPException(400, "还没有保存 Emby 地址或 API Key")
    job_id = _start_scheduled_job(cfg)
    return {"ok": True, "job_id": job_id, **_schedule_view()}


def _scheduler_loop():
    time.sleep(5)
    while True:
        try:
            cfg = _load_schedule()
            if cfg.get("enabled") and cfg.get("url") and cfg.get("api_key"):
                next_run = float(cfg.get("next_run") or 0)
                if next_run and time.time() >= next_run:
                    if _apply_lock.locked():
                        time.sleep(30)
                        continue
                    logger.info("定时任务触发：更新全部媒体库封面")
                    _start_scheduled_job(cfg)
        except Exception as error:
            logger.warning(f"定时任务执行失败：{error}")
        time.sleep(20)


@app.middleware("http")
async def _guards(request, call_next):
    if request.method == "POST":
        try:
            length = int(request.headers.get("content-length") or 0)
        except ValueError:
            length = 0
        if length > 64 * 1024 * 1024:
            return JSONResponse({"detail": "请求体超过 64MB"}, status_code=413)
    response = await call_next(request)
    if request.url.path.startswith("/api/emby"):
        response.headers["Cache-Control"] = "no-store"
    return response


threading.Thread(target=_scheduler_loop, daemon=True).start()

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

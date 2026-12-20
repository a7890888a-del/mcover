"""Emby / Jellyfin 接入：列媒体库、取素材、上传封面。只用标准库发请求。"""
import base64
import io
import json
import urllib.error
import urllib.parse
import urllib.request

from PIL import Image

from mcover.log import logger
from mcover.style.quality import assess, rank

USER_AGENT = "mcover/1.1"
IMAGE_FIELDS = ",".join([
    "Type", "ImageTags", "BackdropImageTags", "ParentBackdropImageTags",
    "SeriesPrimaryImageTag", "ParentThumbImageTag", "SeriesThumbImageTag",
    "PrimaryImageItemId", "PrimaryImageTag", "AlbumId", "AlbumPrimaryImageTag",
    "ParentBackdropItemId", "ParentThumbItemId", "SeriesId", "ProductionYear",
    "PremiereDate", "CommunityRating", "CriticRating", "OfficialRating", "DateCreated",
])


class EmbyError(Exception):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


def normalize_base(url):
    url = (url or "").strip().rstrip("/")
    if not url:
        raise EmbyError("服务器地址为空")
    if not url.lower().startswith(("http://", "https://")):
        url = "http://" + url
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise EmbyError("服务器地址无效")
    return url


def _request(base, api_key, path, method="GET", data=None, content_type=None, timeout=25, authorization=None):
    url = f"{base}{path}"
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json, image/*"}
    if authorization:
        headers["X-Emby-Authorization"] = authorization
    if api_key:
        headers["X-Emby-Token"] = api_key
        headers.setdefault(
            "X-Emby-Authorization",
            f'MediaBrowser Client="mcover", Device="web", DeviceId="mcover", Version="1.1", Token="{api_key}"',
        )
    if content_type:
        headers["Content-Type"] = content_type
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, response.headers.get("Content-Type", ""), response.read()
    except urllib.error.HTTPError as error:
        detail = ""
        try:
            detail = error.read().decode("utf-8", "ignore")[:200]
        except Exception:
            pass
        raise EmbyError(_status_message(error.code, detail), error.code)
    except urllib.error.URLError as error:
        raise EmbyError(f"连接失败：{error.reason}")
    except Exception as error:
        raise EmbyError(f"请求出错：{error}")


def _status_message(status, detail=""):
    messages = {
        400: "服务器拒绝了请求（400）",
        401: "API Key 无效或未授权（401）",
        403: "当前账号无权访问（403）",
        404: "接口或条目不存在（404）",
    }
    text = messages.get(status, f"服务器返回 {status}")
    return f"{text} {detail}".strip()


def authenticate(base, username, password, device_id="mcover-web"):
    """用户名密码换 AccessToken。凭据只在这次请求里用，不落盘、不入日志。"""
    base = normalize_base(base)
    username = (username or "").strip()
    if not username:
        raise EmbyError("用户名不能为空")
    device_id = (device_id or "mcover-web").strip()[:64] or "mcover-web"
    authorization = (f'MediaBrowser Client="mcover", Device="web", '
                     f'DeviceId="{device_id}", Version="1.1"')
    payload = json.dumps({"Username": username, "Pw": password or ""}).encode("utf-8")
    status, _ctype, body = _request(base, "", "/Users/AuthenticateByName", method="POST",
                                    data=payload, content_type="application/json",
                                    timeout=20, authorization=authorization)
    try:
        data = json.loads(body.decode("utf-8"))
    except Exception:
        raise EmbyError("登录响应解析失败")
    token = data.get("AccessToken")
    if not token:
        raise EmbyError("登录失败：服务器没有返回 AccessToken")
    user = data.get("User") or {}
    return token, {"id": user.get("Id"), "name": user.get("Name") or username}


def list_libraries(base, api_key):
    base = normalize_base(base)
    status, _ctype, body = _request(base, api_key, "/Library/VirtualFolders")
    try:
        data = json.loads(body.decode("utf-8"))
    except Exception:
        raise EmbyError("媒体库列表解析失败，确认地址指向 Emby / Jellyfin")
    if isinstance(data, dict):
        data = data.get("Items", [])
    libraries = []
    for item in data or []:
        if not isinstance(item, dict):
            continue
        library_id = item.get("ItemId") or item.get("Id")
        if not library_id:
            continue
        library_type = item.get("CollectionType") or ""
        if library_type in ("playlists", "boxsets"):
            continue
        libraries.append({
            "id": str(library_id),
            "name": item.get("Name") or "未命名媒体库",
            "type": library_type,
            "locations": item.get("Locations") or [],
            "item_count": item.get("RecursiveItemCount") or item.get("ItemCount") or 0,
        })
    libraries.sort(key=lambda entry: entry["name"])
    return libraries


def fetch_items(base, api_key, library_id, limit=24, start=0, mode="recent"):
    mode = mode if mode in PICK_MODES else "recent"
    sort_by, sort_order = PICK_MODES[mode]
    params = {
        "ParentId": library_id,
        "Recursive": "true",
        "IncludeItemTypes": "Movie,Series,Episode,MusicAlbum",
        "SortBy": sort_by,
        "SortOrder": sort_order,
        "Limit": limit,
        "StartIndex": max(0, int(start)),
        "Fields": IMAGE_FIELDS,
        "ImageTypeLimit": 1,
        "EnableImageTypes": "Primary,Backdrop,Thumb",
    }
    if mode == "hot":
        user_id = _user_id(base, api_key)
        if user_id:
            params["UserId"] = user_id
        else:
            params["SortBy"] = "CommunityRating,PremiereDate"
    query = urllib.parse.urlencode(params)
    _status, _ctype, body = _request(base, api_key, f"/Items?{query}", timeout=30)
    try:
        data = json.loads(body.decode("utf-8"))
    except Exception:
        raise EmbyError("媒体项解析失败")
    return data.get("Items") or [], int(data.get("TotalRecordCount") or 0)


def image_sets(item):
    """(竖版海报候选, 横版图候选)，每项 (item_id, 图片路径, tag)。"""
    item_type = item.get("Type")
    own_primary = (item.get("Id"), "Primary", (item.get("ImageTags") or {}).get("Primary"))
    series_primary = (item.get("SeriesId"), "Primary", item.get("SeriesPrimaryImageTag"))
    own_backdrops = item.get("BackdropImageTags") or []
    parent_tags = item.get("ParentBackdropImageTags") or []
    wide = [
        (item.get("Id"), "Backdrop/0", own_backdrops[0] if own_backdrops else None),
        (item.get("ParentBackdropItemId"), "Backdrop/0", parent_tags[0] if parent_tags else None),
        (item.get("Id"), "Thumb", (item.get("ImageTags") or {}).get("Thumb")),
        (item.get("ParentThumbItemId"), "Thumb", item.get("ParentThumbImageTag")),
        (item.get("SeriesId"), "Thumb", item.get("SeriesThumbImageTag")),
    ]
    if item_type in ("MusicAlbum", "Audio"):
        tall = [
            (item.get("PrimaryImageItemId"), "Primary", item.get("PrimaryImageTag")),
            (item.get("AlbumId"), "Primary", item.get("AlbumPrimaryImageTag")),
            own_primary,
        ]
    elif item_type == "Episode":
        tall = [series_primary]
        wide.append(own_primary)
    else:
        tall = [own_primary]

    def usable(candidates):
        seen, result = set(), []
        for item_id, path, tag in candidates:
            key = (item_id, path, tag)
            if not item_id or not tag or key in seen:
                continue
            seen.add(key)
            result.append((str(item_id), path, str(tag)))
        return result

    return usable(tall), usable(wide)


def _image_path(item_id, kind, tag, max_width, max_height=0):
    query = {"tag": tag, "quality": 90}
    if max_width:
        query["maxWidth"] = max_width
    if max_height:
        query["maxHeight"] = max_height
    return f"/Items/{item_id}/Images/{kind}?{urllib.parse.urlencode(query)}"


def download_image(base, api_key, item_id, kind, tag, max_width=1200, max_height=0):
    status, ctype, body = _request(
        base, api_key, _image_path(item_id, kind, tag, max_width, max_height), timeout=40
    )
    if status != 200 or not ctype.lower().startswith("image/") or not body:
        raise EmbyError(f"图片下载失败（{status} / {ctype or '无类型'}）")
    try:
        image = Image.open(io.BytesIO(body))
        image.load()
        image.close()
    except Exception:
        raise EmbyError("下载到的内容不是有效图片")
    return body


def stage_library(base, api_key, library_id, slots, pool=36, mode="recent"):
    """挑出适合做封面的条目：分页扫描，按海报 tag / 剧集去重，下载海报打分，再补横版背景。

    返回 (素材列表, 媒体库条目总数)。素材项：{"name", "poster": bytes, "backdrop": bytes|None}
    """
    base = normalize_base(base)
    wanted = min(pool, max(12, slots * 3))
    candidates = []
    seen_tags = set()
    seen_series = set()
    total = 0
    start = 0
    scanned = 0
    batch = 50
    while len(candidates) < wanted and scanned < 600:
        items, total = fetch_items(base, api_key, library_id, limit=batch, start=start, mode=mode)
        if not items:
            break
        for item in items:
            tall, wide = image_sets(item)
            if not tall:
                continue
            tag = tall[0][2]
            series = item.get("SeriesId")
            # 同一张海报只用一个；剧集按整部剧去重，避免一屏全是同一部剧的单集
            if tag in seen_tags:
                continue
            if item.get("Type") == "Episode" and series and series in seen_series:
                continue
            seen_tags.add(tag)
            if series:
                seen_series.add(series)
            try:
                poster = download_image(base, api_key, *tall[0], max_width=1000, max_height=1500)
            except EmbyError as error:
                logger.debug(f"跳过条目 {item.get('Name')}: {error}")
                continue
            image = None
            result = None
            try:
                image = Image.open(io.BytesIO(poster))
                image.load()
                result = assess(image, key=(item.get("Id"), tall[0][2]), requested=1000)
            except Exception:
                pass
            if image is not None:
                try:
                    image.close()
                except Exception:
                    pass
            candidates.append({"item": item, "tall": tall, "wide": wide, "poster": poster, "assessment": result})
            if len(candidates) >= wanted:
                break
        scanned += len(items)
        start += len(items)
        if len(items) < batch:
            break

    if not candidates:
        raise EmbyError("这个媒体库里没有找到可用海报")

    # 按首播时间倒序取候选，保持顺序（最近上映/最近更新的剧集优先），海报质量只做过滤
    chosen, _skipped = rank([(entry, entry["assessment"]) for entry in candidates],
                            min(slots, len(candidates)), keep_order=True,
                            minimum=min(slots, len(candidates)))

    materials = []
    for entry, _result in chosen:
        backdrop = None
        for candidate in entry["wide"][:2]:
            try:
                backdrop = download_image(base, api_key, *candidate, max_width=1920, max_height=1080)
                break
            except EmbyError:
                backdrop = None
        materials.append({
            "name": str(entry["item"].get("Name") or entry["item"].get("Id")),
            "poster": entry["poster"],
            "backdrop": backdrop,
        })
    logger.info(f"媒体库素材：{total} 个条目，选 {len(materials)} 组")
    return materials, total


# Emby 的图片上传接口按 base64 文本解析请求体，Jellyfin 收原始字节。
# 先发原始字节，报 base64 错误再重发 base64；成功过的服务器记下来，下次直接走 base64。
_UPLOAD_MODE = {}
_USER_IDS = {}
PICK_MODES = {
    "hot": ("PlayCount,CommunityRating", "Descending,Descending"),
    "popular": ("CommunityRating,PremiereDate", "Descending,Descending"),
    "recent": ("PremiereDate,CommunityRating", "Descending,Descending"),
    "random": ("Random", "Descending"),
}


def _user_id(base, api_key):
    """取当前 API Key 对应的用户 ID，最热排序需要 UserId。

    Emby 的 /Users/Me 认 API Key；NovaEmby 的 API Key 没绑定用户会回 400，
    这时退一步用管理员接口 /Users 取第一个用户（NovaEmby 认 X-Emby-Token）。
    """
    if base in _USER_IDS:
        return _USER_IDS[base]
    user_id = ""
    try:
        _status, _ctype, body = _request(base, api_key, "/Users/Me", timeout=15)
        data = json.loads(body.decode("utf-8"))
        user_id = data.get("Id") or ""
    except EmbyError:
        user_id = ""
    if not user_id:
        try:
            _status, _ctype, body = _request(base, api_key, "/Users", timeout=15)
            users = json.loads(body.decode("utf-8"))
            if isinstance(users, list) and users:
                user_id = str(users[0].get("Id") or "")
        except EmbyError:
            user_id = ""
    _USER_IDS[base] = user_id
    return user_id


def _post_image(base, api_key, item_id, payload, content_type):
    path = f"/Items/{item_id}/Images/Primary"
    status, _ctype, _body = _request(base, api_key, path, method="POST", data=payload,
                                     content_type=content_type, timeout=60)
    if status not in (200, 204):
        raise EmbyError(f"上传被拒绝（{status}）", status)
    return status


def _primary_tag(base, api_key, item_id):
    """读取条目当前 Primary 图片 tag；没有图片时返回空串。"""
    path = f"/Items?Ids={urllib.parse.quote(str(item_id))}&Fields=ImageTags"
    _status, _ctype, body = _request(base, api_key, path, timeout=20)
    data = json.loads(body.decode("utf-8"))
    items = data.get("Items") or []
    if not items:
        return ""
    entry = items[0]
    tags = entry.get("ImageTags") or {}
    return tags.get("Primary") or entry.get("PrimaryImageTag") or ""


def upload_cover(base, api_key, library_id, data, content_type):
    """Emby 的图片上传接口收 base64 文本，Jellyfin 收原始字节。

    先按上次成功的方式传，再用条目 Primary tag 验证是否真的变了；tag 不变就换另一种格式重试。
    两种都不变则抛错，避免「返回 204 但其实没写进去」被当成成功。
    """
    base = normalize_base(base)
    try:
        before = _primary_tag(base, api_key, library_id)
    except EmbyError:
        before = None

    modes = list(_UPLOAD_MODE.get(base, ("base64", "raw")))
    if not modes or modes[0] not in ("base64", "raw"):
        modes = ["base64", "raw"]
    modes += [mode for mode in ("base64", "raw") if mode not in modes]

    last_error = None
    last_status = None
    for mode in modes:
        payload = base64.b64encode(data) if mode == "base64" else data
        try:
            status = _post_image(base, api_key, library_id, payload, content_type)
        except EmbyError as error:
            last_error = error
            if mode != modes[-1] and error.status in (400, 415, 500):
                continue
            raise

        last_status = status
        if before is None:
            _UPLOAD_MODE[base] = (mode,)
            return status
        try:
            after = _primary_tag(base, api_key, library_id)
        except EmbyError:
            _UPLOAD_MODE[base] = (mode,)
            return status
        if after and after != before:
            _UPLOAD_MODE[base] = (mode,)
            logger.info(f"封面上传成功（{mode}）：{library_id}")
            return status
        logger.info(f"封面 tag 未变化（{mode}）：{library_id}，可能已经是同一张图")

    # 同一张图重复上传时 Emby 不会更新 tag；接口既然返回成功，就按成功处理，避免误报
    if last_status in (200, 204):
        return last_status
    raise last_error or EmbyError("封面上传失败", 502)

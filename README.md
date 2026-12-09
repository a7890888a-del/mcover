# 动态封面工坊 · 独立版（mcover）

让 Emby / Jellyfin 媒体库的封面动起来。从 [wio-ki/MoviePilot-Plugins](https://github.com/wio-ki/MoviePilot-Plugins) 的「动态封面工坊」插件里把渲染内核剥出来，去掉 MoviePilot 依赖，做成一个开箱即用的 Web 服务。

> 本仓库为唯一维护源：**https://github.com/a7890888a-del/mcover**。旧地址 `xiguazhu1998/mcover` 已停止更新，仅作历史归档。

- 35 款封面构图，全部支持静态 JPEG 与动态 GIF；除传统几款外，「霓虹」「胶片」「构成」「极简」「杂志」「票根」「分屏」「影院」「聚光」「海报墙」「竖排」「毛玻璃」「便当盒」「渐变」「大字」「时间轴」「画中画」「色卡」「折页」「库卡」系列（含细雪）的底图和文字保持静止，动效只发生在海报格子里，一张换下一张
- 从 Emby / Jellyfin 拉取海报和背景图，自动按人脸/内容取景，生成后可直接写回库封面
- 也可以完全本地使用：拖几张海报进来就能出图，不连媒体服务器
- 27 款可选中西文字体，支持字号缩放与实时预览
- 一键应用到全部媒体库，后台任务 + 实时进度 + 取消
- Emby 支持 API Key 或账号密码登录，凭据只存在浏览器

![示例](static/examples/style_7.webp)

## 一键安装（推荐）

```bash
curl -fsSL https://raw.githubusercontent.com/a7890888a-del/mcover/main/install.sh | bash
```

脚本会检查 Docker / Compose、下载仓库、构建并启动，默认装到 `~/mcover`、端口 `8031`。可以覆盖：

```bash
MCOVER_DIR=/opt/mcover MCOVER_PORT=8080 \
  curl -fsSL https://raw.githubusercontent.com/a7890888a-del/mcover/main/install.sh | bash
```

打开 `http://<主机IP>:8031`。

## 手动 Docker Compose

```bash
git clone https://github.com/a7890888a-del/mcover.git
cd mcover
docker compose up -d --build
```

## 只要一个 compose 文件（不克隆仓库）

```bash
curl -fsSL https://raw.githubusercontent.com/a7890888a-del/mcover/main/docker-compose.remote.yml -o compose.yml
docker compose -f compose.yml up -d --build
```

远程 compose 用 GitHub 源码作为构建上下文，BuildKit 会自己拉代码，效果和本地 clone 一样。

## 或者用 Docker 直接跑

```bash
git clone https://github.com/a7890888a-del/mcover.git
cd mcover
docker build -t mcover .
docker run -d --name mcover -p 8031:8031 --restart unless-stopped mcover
```

三个环境变量：`MCOVER_DIR`（安装目录）、`MCOVER_PORT`（宿主端口）、`MCOVER_REPO`（自定义仓库地址）。

镜像基于 `python:3.12-alpine`，ffmpeg 用静态版本一起打包（GIF 编码用），不需要额外装依赖。国内网络构建慢时可以指定 PyPI 镜像：

```bash
PIP_INDEX_URL=https://mirrors.aliyun.com/pypi/simple/ docker compose build
```

## 本机直接跑（可选）

需要 Python 3.10+、Pillow、numpy、fastapi、uvicorn、ffmpeg：

```bash
pip install -r requirements.txt
./run.sh          # 默认 0.0.0.0:8031，可用 PORT 环境变量改端口
```

## 使用

### 本地素材

1. 上传海报（可多选，竖版效果最好），可选上传横版背景图，按序号与海报配对
2. 选风格、字体、字号
3. 「生成封面」出图，可下载 JPEG / GIF

### 接 Emby / Jellyfin

1. 填服务器地址；API Key 或用户名密码二选一，点「连接」
2. 选择媒体库，主标题会自动跟着库名；手动改过就保留你的标题
3. 选图模式：**最近上映 / 最热 / 热门 / 随机**（只影响从 Emby 取哪些海报）
4. 「生成预览」只看效果不写回；「生成并写回 Emby」才会替换库封面
5. 「一键应用到全部媒体库」会逐库生成并上传，进度可实时查看、可取消

> 地址是**服务端**去访问的：填容器能连到的地址。外网 Emby 用域名/公网端口，`192.168.x.x` 只有同一局域网能连。

凭据保存在浏览器 `localStorage` + 同源 Cookie；面板里的「复制配置链接」可以生成一个带 `#cfg=` 的地址，换域名或清缓存后打开它即可恢复（链接内含凭据，注意保管）。

## 定时更新

页面「定时更新」面板里填间隔（小时）、Emby 地址和 **API Key**，保存后服务端会按间隔自动对全部媒体库
生成封面并写回，风格、字体、分辨率使用页面当前设置。

- 定时任务会保存风格、字体、分辨率和选图模式，按间隔自动执行
- 配置保存在容器的 `/app/data/schedule.json`（权限 600，含明文 API Key），Compose 已挂载 `./data`
- 用 API Key，不要用账号密码换来的 token，token 会过期
- 也可以用 `POST /api/schedule/run` 立即触发一次

## API

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/styles` | 风格列表 |
| GET | `/api/fonts` | 字体列表（`key` / `label` / 是否支持中文） |
| GET | `/api/font-preview` | 字体预览 PNG（`style`、`main_font`、`sub_font`、`text`、`subtitle`、`scale`） |
| POST | `/api/generate` | 本地素材生成，JSON + base64 图片 |
| POST | `/api/emby/login` | 用户名密码换 AccessToken |
| POST | `/api/emby/libraries` | 媒体库列表 |
| POST | `/api/emby/generate` | 单库生成（`upload` 控制是否写回） |
| POST | `/api/emby/apply-all` | 批量应用，返回 `job_id` |
| GET | `/api/emby/jobs/{id}` | 批量任务进度 |
| POST | `/api/emby/jobs/{id}/cancel` | 取消批量任务 |
| POST | `/api/emby/upload` | 把已有图片推到指定条目 |
| GET | `/api/health` | 健康检查 |

`/api/generate` 请求示例：

```json
{
  "title": "我的影视库",
  "subtitle": "共 42 部影片",
  "style": 9,
  "animated": false,
  "width": 1920,
  "height": 1080,
  "posters": ["<base64>"],
  "backdrops": ["<base64>"],
  "main_font": "zcoolkuaile",
  "sub_font": "wenkai",
  "overrides": {"scale": 1.1}
}
```

## 目录

```text
mcover/web.py                 HTTP 服务、批量任务
mcover/emby.py                Emby/Jellyfin 登录、素材、上传
mcover/fonts.py               字体解析与缺字回退
mcover/style/covers.py        8 款横版构图 + GIF 编码
mcover/style/poster_covers.py 4 款海报构图
mcover/style/framing.py       取景与人脸检测
static/index.html             网页界面
fonts/                        27 款字体
scripts/render_thumbs.py      重新生成示例缩略图
```

## 说明

- 批量任务在服务端后台线程里串行跑，一次只允许一个；关掉页面任务仍会继续
- GIF 分辨率建议 320×180 ~ 640×360，1920×1080 的 GIF 会很大也很慢
- 服务本身没有登录鉴权，公网部署请自行加反向代理认证或限制访问

## 致谢与许可

- 封面构图、取景、排版逻辑来自 [wio-ki/MoviePilot-Plugins](https://github.com/wio-ki/MoviePilot-Plugins) 的 `mediacovergenerator` 插件，原作者 Kioo
- 示例缩略图使用吉卜力工作室官网公开的场面写真（[来源与编号](https://www.ghibli.jp/info/013344/)），版权归 Studio Ghibli 及各作品权利人
- 字体来自各开源项目，授权见 [`fonts/README.md`](fonts/README.md) 与 [`fonts/licenses/`](fonts/licenses/)
- 本项目沿用上游的 **GPL-3.0** 许可，见 [LICENSE](LICENSE)

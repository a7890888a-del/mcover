# 封面工坊 · NovaEmby 插件

把 mcover（封面工坊）接进 [NovaEmby](https://github.com/Mzxya/novaemby-plugins) 的「插件」菜单：内嵌封面工坊网页、一键给全部媒体库换封面，并提供 NovaEmby 计划任务。

插件 ID `mcover`，版本 `0.1.0`，协议 1，NovaEmby ≥ 0.17.0。

## 安装

**上传 zip（推荐）**：NovaEmby 控制台 → 插件 → 上传安装，选 `dist/mcover-0.1.0.zip`，勾选「我了解风险」。或者用接口：

```bash
curl -X POST "http://192.168.1.122:8099/api/v1/admin/plugin/upload?confirmUnsigned=true" \
  -H "X-Emby-Token: <管理员 API 密钥>" -H "Content-Type: application/zip" \
  --data-binary @dist/mcover-0.1.0.zip
```

> NovaEmby 的插件功能需要激活；没激活时插件状态是 `unlicensed`，装不上也跑不起来。

## 装好之后

左侧「插件」菜单里多一项 **封面工坊**：

- 页面主体直接内嵌 mcover 网页（35 款风格、27 款字体、本地素材、Emby 选图……都在里面）
- 顶部状态胶囊：`在线 · 35 款风格 · 27 款字体`
- 「全部库换封面」按钮：按插件设置里的风格 / 选图模式 / 尺寸，对全部媒体库生成并写回封面，带进度条和取消
- 「新窗口打开」：把 mcover 单独开一个标签页

## 插件设置

| 设置 | 说明 |
|--|--|
| 封面工坊地址 `mcoverUrl` | mcover 服务地址，默认 `http://192.168.1.122:8031` |
| 媒体服务器地址 `embyUrl` | mcover 从哪个 Emby / NovaEmby 取海报并写回，例如 `http://192.168.1.122:8099` |
| Emby API 密钥 `apiKey` | NovaEmby「API 密钥」里新建，供 mcover 读媒体库、写封面 |
| 封面风格 `style` | 1–35，默认 32「库卡」 |
| 选图模式 `pickMode` | `recent` 最近上映/更新、`hot` 最热、`popular` 热门、`random` 随机 |
| 动态 GIF `animated` | 开 = 动态封面（慢、体积大），关 = 静态 JPEG |
| 封面宽/高 `width` / `height` | 默认 640×360 |
| 主标题字体 `mainFont` | 留空跟随风格；例如 `zcoolkuaile`、`serifblack` |

> 地址都是「mcover 所在机器」视角：mcover 跑在 9022 宿主机的 8031，NovaEmby 在 8099，填内网 IP 即可（`mcover` 容器能访问 `192.168.1.122:8099`）。

## 计划任务

插件带一个任务 **封面工坊：全部媒体库换封面**（Key `Refresh`），第一次安装默认关闭、默认触发器每天 04:30。到点在 NovaEmby「计划任务」里跑，调用 mcover 的「一键应用全部媒体库」并轮询进度（进度条、可取消）。条件不满足（没配地址 / API 密钥）会记为「跳过」。

## 接口

| 方法 | 路径 | 权限 | 说明 |
|--|--|--|--|
| GET | `/api/mcover/page` | admin | 插件网页（`page.path`） |
| GET | `/api/mcover/status` | admin | mcover 健康、风格数、字体数、是否已配置 |
| POST | `/api/mcover/refresh` | admin | 开始全部媒体库换封面，返回 `{jobId}` |
| GET | `/api/mcover/refresh/{id}` | admin | 任务进度（透传 mcover `/api/emby/jobs/{id}`） |
| POST | `/api/mcover/refresh/{id}/cancel` | admin | 取消任务 |

POST 需要带 `X-Nova-CSRF` 头（值是 `nova_csrf` cookie），页面里已经处理。

## 目录

```
novaemby/
  manifest.json          插件清单
  plugin/main.go         插件程序（Go）
  plugin/assets/page.html 插件网页
  sdk/                   NovaEmby 插件 SDK（来自 Mzxya/novaemby-plugins）
  build.sh               编译 + 打包（Docker 里的 golang 镜像）
  pack.py                打 zip
  dist/mcover-0.1.0.zip  成品（上传到 NovaEmby 用这个）
```

重新打包：

```bash
sh build.sh        # 生成 dist/mcover-<版本>.zip
```

改版本号就改 `manifest.json` 的 `version`，再 `sh build.sh`。

#!/usr/bin/env python3
"""把 manifest.json 和编译好的二进制打成 NovaEmby 插件包。

包结构（与官方 hello 插件一致）：
    manifest.json
    bin/mcover-linux-amd64   (0755)
    bin/mcover-linux-arm64   (0755)
"""
import json
import os
import zipfile

ROOT = os.path.dirname(os.path.abspath(__file__))
MANIFEST = os.path.join(ROOT, "manifest.json")


def main():
    m = json.load(open(MANIFEST, encoding="utf-8"))
    out = os.path.join(ROOT, "dist", f"{m['id']}-{m['version']}.zip")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    entries = [("manifest.json", "manifest.json", 0o644)]
    for plat, rel in m["entry"].items():
        src = os.path.join(ROOT, "dist", rel)
        if not os.path.exists(src):
            raise SystemExit(f"缺少 {rel}（{plat}），先编译：sh build.sh")
        entries.append((os.path.join("dist", rel), rel, 0o755))

    fixed = (2026, 12, 20, 0, 0, 0)  # 固定时间，同样输入得到同样 zip
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for src_rel, arc, mode in entries:
            data = open(os.path.join(ROOT, src_rel), "rb").read()
            zi = zipfile.ZipInfo(arc, date_time=fixed)
            zi.external_attr = mode << 16
            zi.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(zi, data)
    print(out, os.path.getsize(out))


if __name__ == "__main__":
    main()

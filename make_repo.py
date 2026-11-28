#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
make_repo.py — 把 deb 文件夹一键生成 Sileo / APT 软件源

用法:
    python make_repo.py <deb目录> <输出目录> [源图标.png]

示例:
    python make_repo.py ./debs ./repo ./CydiaIcon.png

生成的目录结构（把这个目录整体上传到静态托管即可）:
    repo/
    ├── Packages          # 纯文本索引
    ├── Packages.gz       # 压缩索引（Sileo 也会用）
    ├── Packages.bz2
    ├── Packages.xz
    ├── Release           # 仓库元数据（含校验和、源显示名）
    ├── CydiaIcon.png     # 源图标（提供时自动拷贝）
    └── debs/xxx.deb      # 拷贝进来的安装包

之后在 Sileo 里「添加源」，填这个目录的公开 URL 即可。
"""

import os
import sys
import io
import gzip
import bz2
import lzma
import hashlib
import tarfile
import shutil
import datetime


def parse_deb_control(deb_path: str) -> str:
    """从 .deb 中取出 control 文本。deb 是 ar 归档，内含 control.tar.* 与 data.tar.*"""
    with open(deb_path, "rb") as f:
        magic = f.read(8)
        if magic != b"!<arch>\n":
            raise ValueError(f"不是有效的 deb(ar) 文件: {deb_path}")
        members = {}
        while True:
            hdr = f.read(60)
            if len(hdr) < 60:
                break
            name = hdr[0:16].decode(errors="replace").strip()
            try:
                size = int(hdr[48:58].decode().strip())
            except ValueError:
                break
            data = f.read(size)
            if size % 2:
                f.read(1)
            members[name] = data

    for name, data in members.items():
        if name.startswith("control.tar"):
            raw = io.BytesIO(data)
            # 依据扩展名选择解压器
            if name.endswith(".gz"):
                raw = gzip.GzipFile(fileobj=raw)
            elif name.endswith(".bz2"):
                raw = bz2.BZ2File(raw)
            elif name.endswith(".xz"):
                raw = lzma.LZMAFile(raw)
            elif name.endswith(".lzma"):
                raw = lzma.LZMAFile(raw)
            tf = tarfile.open(fileobj=raw)
            for m in tf.getmembers():
                base = os.path.basename(m.name)
                if base == "control":
                    return tf.extractfile(m).read().decode("utf-8", errors="replace")
    raise ValueError(f"deb 中没有 control 文件: {deb_path}")


def file_hashes(path: str):
    md5 = hashlib.md5()
    sha256 = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            md5.update(chunk)
            sha256.update(chunk)
    return md5.hexdigest(), sha256.hexdigest(), os.path.getsize(path)


def main():
    if len(sys.argv) not in (3, 4):
        print(__doc__)
        sys.exit(1)
    src_dir, out_dir = sys.argv[1], sys.argv[2]
    icon_path = sys.argv[3] if len(sys.argv) == 4 else None

    deb_out = os.path.join(out_dir, "debs")
    os.makedirs(deb_out, exist_ok=True)

    # 源图标（可选）：拷贝到源根目录（就地模式下源=目标，跳过）
    if icon_path:
        if not os.path.isfile(icon_path):
            print(f"[!] 找不到图标文件: {icon_path}")
            sys.exit(1)
        dst_icon = os.path.join(out_dir, "CydiaIcon.png")
        if os.path.abspath(icon_path) != os.path.abspath(dst_icon):
            shutil.copy2(icon_path, dst_icon)
        print(f"[+] 源图标就绪 CydiaIcon.png")

    deb_files = sorted(
        f for f in os.listdir(src_dir)
        if f.lower().endswith(".deb") and os.path.isfile(os.path.join(src_dir, f))
    )
    if not deb_files:
        print(f"[!] {src_dir} 里没有 .deb 文件")
        sys.exit(1)

    entries = []
    in_place = os.path.abspath(src_dir) == os.path.abspath(deb_out)
    for fn in deb_files:
        src = os.path.join(src_dir, fn)
        md5, sha256, size = file_hashes(src)
        # 用内容哈希生成唯一文件名：内容变化 → 文件名变化 → 永不撞 CDN 缓存
        dst_name = f"{os.path.splitext(fn)[0]}-{md5[:8]}.deb"
        dst = os.path.join(deb_out, dst_name)
        if in_place:
            # 就地模式（源仓库里 debs/ 即输出目录）：直接重命名，不复制
            if dst != src and not os.path.exists(dst):
                shutil.move(src, dst)
            dst_name = os.path.basename(dst)
        else:
            shutil.copy2(src, dst)
        control = parse_deb_control(dst)
        # 在 control 末尾补充索引字段（APT 规范：同一段落，不能有空行）
        if not control.endswith("\n"):
            control += "\n"
        control += (
            f"Filename: debs/{dst_name}\n"
            f"Size: {size}\n"
            f"MD5sum: {md5}\n"
            f"SHA256: {sha256}\n"
        )
        entries.append(control)
        print(f"[+] 已收录 {fn} -> debs/{dst_name}")

    packages = "\n".join(entries)
    if not packages.endswith("\n"):
        packages += "\n"

    # 写 Packages 及各压缩变体
    pkg_path = os.path.join(out_dir, "Packages")
    with open(pkg_path, "wb") as f:
        f.write(packages.encode("utf-8"))
    with open(pkg_path + ".gz", "wb") as f:
        f.write(gzip.compress(packages.encode("utf-8")))
    with open(pkg_path + ".bz2", "wb") as f:
        f.write(bz2.compress(packages.encode("utf-8")))
    with open(pkg_path + ".xz", "wb") as f:
        f.write(lzma.compress(packages.encode("utf-8")))

    # Release 文件（含 Packages 的校验和，部分客户端会检查）
    def sums(path):
        md5, sha256, size = file_hashes(path)
        return md5, sha256, size

    date = datetime.datetime.now(datetime.timezone.utc).strftime("%a, %d %b %Y %H:%M:%S UTC")

    # Release 必须列出 Packages 及所有压缩变体的校验和，
    # 否则 Sileo 校验 Packages.xz/.gz/.bz2 时会报 "Hash ... is invalid"
    variants = [(fname, os.path.join(out_dir, fname))
                for fname in ("Packages", "Packages.gz", "Packages.bz2", "Packages.xz")]
    md5_lines, sha_lines = [], []
    for fname, path in variants:
        md5, sha, size = sums(path)
        md5_lines.append(f" {md5} {size} {fname}")
        sha_lines.append(f" {sha} {size} {fname}")

    release = (
        "Origin: q0124\n"
        "Label: q0124\n"
        "Suite: stable\n"
        "Version: 1.0\n"
        "Codename: stable\n"
        "Architectures: iphoneos-arm64e iphoneos-arm64\n"
        "Components: main\n"
        "Description: q0124 个人软件源\n"
        f"Date: {date}\n"
        "MD5Sum:\n" + "\n".join(md5_lines) + "\n"
        "SHA256:\n" + "\n".join(sha_lines) + "\n"
    )
    with open(os.path.join(out_dir, "Release"), "w", encoding="utf-8") as f:
        f.write(release)

    # GitHub Pages 用：禁用 Jekyll 处理，避免文件被忽略导致 404
    open(os.path.join(out_dir, ".nojekyll"), "w").close()

    print()
    print(f"[OK] 源已生成: {os.path.abspath(out_dir)}")
    print(f"     包数量: {len(deb_files)}")
    print("     把这个目录整体上传到静态托管，然后在 Sileo 里添加源的公开 URL")


if __name__ == "__main__":
    main()

# -*- coding: utf-8 -*-
"""下载语义检索所需的本地 embedding 模型（bge-small-zh-v1.5 int8 ONNX）。

用法：
    python scripts/download_model.py

说明：
- 只依赖标准库 urllib，不需要 curl 或额外安装包。
- 三个文件合计约 24MB，首次下载后完全离线使用。
- 已存在的文件会跳过，可用 --force 强制重新下载。
"""
import argparse
import os
import sys
import urllib.request

PROJECT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL_DIR = os.path.join(PROJECT, "models", "bge-small-zh-v1.5")
BASE = "https://modelscope.cn/api/v1/models/Xenova/bge-small-zh-v1.5/repo"

FILES = [
    ("model_int8.onnx", "onnx/model_int8.onnx"),
    ("tokenizer.json", "tokenizer.json"),
    ("config.json", "config.json"),
]


def url_for(repo_path):
    return "%s?Revision=master&FilePath=%s" % (BASE, repo_path.replace("/", "%2F"))


def download(name, repo_path, force=False):
    dest = os.path.join(MODEL_DIR, name)
    if os.path.exists(dest) and not force:
        size = os.path.getsize(dest)
        if size > 0:
            print("[skip] %s 已存在 (%.1f MB)" % (name, size / 1024 / 1024))
            return True
    os.makedirs(MODEL_DIR, exist_ok=True)
    tmp = dest + ".part"
    url = url_for(repo_path)
    print("[download] %s -> %s" % (name, dest))
    try:
        def _progress(block_num, block_size, total_size):
            if total_size <= 0:
                return
            got = min(block_num * block_size, total_size)
            pct = got * 100 // total_size
            if block_num % 32 == 0:
                print("  %.1f%% (%.1f/%.1f MB)" % (
                    pct, got / 1024 / 1024, total_size / 1024 / 1024))

        urllib.request.urlretrieve(url, tmp, reporthook=_progress)
        os.replace(tmp, dest)
        print("[ok] %s (%.1f MB)" % (name, os.path.getsize(dest) / 1024 / 1024))
        return True
    except Exception as e:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass
        print("[error] 下载 %s 失败: %s" % (name, e), file=sys.stderr)
        print("  可手动从 https://modelscope.cn/models/Xenova/bge-small-zh-v1.5/files 下载到 models/bge-small-zh-v1.5/", file=sys.stderr)
        return False


def main():
    parser = argparse.ArgumentParser(description="下载本地语义检索模型")
    parser.add_argument("--force", action="store_true", help="强制重新下载已存在的文件")
    args = parser.parse_args()

    print("模型目录: %s" % MODEL_DIR)
    ok = True
    for name, repo_path in FILES:
        if not download(name, repo_path, args.force):
            ok = False
    if ok:
        print("\n完成。现在可以运行 python -m semantic.evaluate 验证检索效果。")
    else:
        print("\n部分文件下载失败，请检查网络或手动下载。", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()

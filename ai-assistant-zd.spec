# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller one-folder 打包配置。

用法：pyinstaller ai-assistant-zd.spec --noconfirm
产物：dist/ai-assistant-zd/
"""
import os

block_cipher = None

SPEC_DIR = os.path.dirname(os.path.abspath(SPEC_FILE))
HIDDEN_IMPORTS = [
    "semantic",
    "semantic.embedder",
    "semantic.index",
    "semantic.retriever",
    "semantic.bm25",
    "onnxruntime",
    "tokenizers",
]

a = Analysis(
    ["main.py"],
    pathex=[SPEC_DIR],
    binaries=[],
    datas=[
        ("config.example.json", "."),
        ("requirements.txt", "."),
    ],
    hiddenimports=HIDDEN_IMPORTS,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="ai-assistant-zd",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="ai-assistant-zd",
)

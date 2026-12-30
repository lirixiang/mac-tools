# -*- mode: python ; coding: utf-8 -*-
# onedir 打包：输出 dist/qinghua/ 目录（含 qinghua 可执行文件与 _internal/）
# 相比 onefile，启动无需每次解压到临时目录，避免 macOS 对临时目录内动态库的
# 重复校验，终端启动耗时从 ~2.5s 降到 ~0.03s。

a = Analysis(
    ['src/cli/main.py'],
    pathex=['.'],
    binaries=[],
    datas=[
        ('SweetNothings.db', '.'),
        ('src/frontend/dist', 'frontend'),
    ],
    hiddenimports=[
        'uvicorn.logging',
        'uvicorn.loops',
        'uvicorn.loops.auto',
        'uvicorn.protocols',
        'uvicorn.protocols.http',
        'uvicorn.protocols.http.auto',
        'uvicorn.protocols.websockets',
        'uvicorn.protocols.websockets.auto',
        'uvicorn.lifespan',
        'uvicorn.lifespan.on',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['tkinter', 'pytest', 'pytest_asyncio', '_pytest'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='qinghua',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='qinghua',
)

from asyncio import run
from asyncio.exceptions import CancelledError
from contextlib import suppress
from pathlib import Path
from sys import argv

from source import Settings
from source import XHS
from source import XHSDownloader
from source import cli
from source.application.motion_photo import batch_merge


async def app():
    async with XHSDownloader() as xhs:
        await xhs.run_async()


async def api_server(
    host="0.0.0.0",
    port=5556,
    log_level="info",
):
    async with XHS(**Settings().run()) as xhs:
        await xhs.run_api_server(
            host,
            port,
            log_level,
        )


async def mcp_server(
    transport="streamable-http",
    host="0.0.0.0",
    port=5556,
    log_level="INFO",
):
    async with XHS(**Settings().run()) as xhs:
        await xhs.run_mcp_server(
            transport=transport,
            host=host,
            port=port,
            log_level=log_level,
        )


async def merge_motion_photos():
    settings = Settings().run()
    folder_name = settings.get("folder_name", "Download")
    from source.module.static import ROOT

    args = argv[2:]
    delete = "--delete" in args or "-d" in args
    # 取第一个非 flag 参数作为目录
    scan_dir = ROOT / folder_name
    for a in args:
        if not a.startswith("-"):
            scan_dir = Path(a)
            break
    if not scan_dir.is_dir():
        print(f"目录不存在: {scan_dir}")
        return
    print(f"扫描目录: {scan_dir}")
    if delete:
        print("合成成功后将删除原始文件")
    success, skipped, failures = await batch_merge(
        scan_dir,
        delete_original=delete,
    )
    print(f"合成完成: 成功 {success} 个, 跳过 {skipped} 个(无配对/已存在)")
    if failures:
        print(f"失败 {len(failures)} 个:")
        for f in failures:
            print(f"  - {f}")


if __name__ == "__main__":
    with suppress(
        KeyboardInterrupt,
        CancelledError,
    ):
        # TODO: 重构优化
        if len(argv) == 1:
            run(app())
        elif argv[1].upper() == "API":
            run(api_server())
        elif argv[1].upper() == "MCP":
            run(mcp_server())
            # run(mcp_server("stdio"))
        elif argv[1].upper() == "MERGE":
            run(merge_motion_photos())
        else:
            cli()

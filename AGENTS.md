# AGENTS.md

## 项目简介

XHS-Downloader：Python 3.12+ 编写的小红书（XiaoHongShu / RedNote）内容采集下载工具。支持四种运行模式：TUI（默认）、CLI、FastAPI REST 服务器、MCP 服务器。

## 常用命令

```bash
# 安装依赖（uv 为包管理器）
uv sync --frozen

# 运行 TUI（默认模式）
python main.py

# 运行 CLI
python main.py -- <click 参数>

# 运行 API 服务器（端口 5556）
python main.py API

# 运行 MCP 服务器（端口 5556）
python main.py MCP

# 代码检查与格式化（ruff，配置在 pyproject.toml 中）
uv run ruff check source/
uv run ruff format source/

# 构建独立可执行文件（cx_Freeze，开发依赖）
uv run python setup.py build_exe --build-exe dist/XHS-Downloader
```

本项目**没有测试**——无 pytest、无测试目录、无测试配置。

## 项目结构

```
main.py                  入口文件 — 根据 argv 分发到 TUI/CLI/API/MCP 模式
source/
  __init__.py            导出: XHS, XHSDownloader, cli, Settings
  application/
    app.py               XHS 类（单例）— 核心调度器，负责提取与下载
    download.py           异步文件下载器
    explore.py            HTML 数据提取逻辑
    image.py              图片链接处理（WEBP/PNG/JPEG/HEIC/AVIF）
    video.py              视频链接处理，支持分辨率/码率偏好
    request.py            HTTP 客户端（httpx + curl_cffi 用于 TLS 指纹伪装）
    user_posted.py        用户主页作品抓取
  TUI/                   基于 Textual 的终端界面（XHSDownloader App）
  CLI/                   基于 Click 的命令行（main.py 通过 `cli()` 分发）
  module/
    settings.py           JSON 配置文件管理（settings.json）
    static.py             版本号、常量、ROOT 路径、文件签名、请求头
    recorder.py           SQLite 记录器: IDRecorder, DataRecorder, MapRecorder
    manager.py            Manager — 中心化配置/状态管理器
    model.py              Pydantic 模型（ExtractParams, ExtractData）
    script.py             WebSocket ScriptServer，用于油猴脚本通信
    note_info.py          作品信息文件生成器（txt/md）
    tools.py              retry 装饰器、日志、sleep_time
    mapping.py            作者 ID → 昵称 映射缓存
  expansion/
    cleaner.py            文件名清理
    converter.py          HTML 转字典
    browser.py            浏览器 Cookie 提取（当前已注释禁用）
    namespace.py          点访问字典包装器
  translation/           gettext 国际化（_() 函数, switch_language）
locale/                  .po/.mo 翻译文件（zh_CN, en_US）
static/                  TCSS 样式、图标、油猴脚本 JS
```

## 关键模式

- **XHS 是单例类**（`__new__` 重写），每个进程只存在一个实例。
- **异步上下文管理器**：始终使用 `async with XHS(...) as xhs:`，内部管理 SQLite 连接。
- **ROOT 路径**（`source/module/static.py:8-13`）：冻结模式下解析为可执行文件旁的 `Volume/`，否则为项目根目录旁的 `Volume/`。配置、数据库、下载文件均存放于此。
- **配置文件**为 JSON 格式（ROOT 下的 `settings.json`），`Settings` 类会自动创建默认配置并迁移旧路径。
- **三个 SQLite 数据库**（通过 aiosqlite）：`ExploreID.db`（下载记录）、`ExploreData.db`（采集数据）、`MappingData.db`（作者昵称缓存）。
- **国际化**：所有面向用户的字符串使用 `_("中文文本")`，翻译函数在 `source/translation/translate.py`。添加新语言见 `locale/README.md`。
- **版本号**定义在 `source/module/static.py`（`VERSION_MAJOR`、`VERSION_MINOR`、`VERSION_BETA`），需手动与 `pyproject.toml` 中的版本保持同步。

## 需要注意的依赖

- `curl_cffi`：用于 HTTP 请求中的 TLS 指纹伪装——不是标准 httpx 替代品，专门处理反爬检测。
- `fastmcp`：MCP 服务器支持（Model Context Protocol），用于 AI 工具集成。
- `textual`：TUI 框架，样式文件在 `static/XHS-Downloader.tcss`。
- `lxml`：HTML 解析，用于数据提取。
- `pyperclip`：TUI 模式下的剪贴板监控。
- `cx_Freeze` + `nuitka` + `pycryptodome`：仅开发用，用于构建独立可执行文件。

## 项目约定

- 要求 Python 3.12+（`requires-python = ">=3.12"`）。
- 使用 ruff 做代码检查与格式化（行宽 88，兼容 Black 风格，目标 py312）。
- PyPI 镜像配置为 `https://mirrors.ustc.edu.cn/pypi/simple`（在 `pyproject.toml` 中）。
- `.python-version` 文件锁定 3.12。
- 项目整体不强制类型注解；Pydantic 模型仅用于 API 请求/响应的 schema 校验。
- 中文是代码注释、数据字典键名（如 `"下载地址"`、`"作品ID"`）、提交信息和界面文案的主要语言，英文为辅助语言。
- 数据字典的键名为中文字符串——修改提取或下载逻辑时，必须精确匹配这些键名。

## Docker

两阶段构建：`python:3.12-bullseye` 构建阶段 → `python:3.12-slim` 运行时。暴露端口 5556，挂载 `/app/Volume` 用于持久化数据。默认 CMD 仅启动 TUI 模式。

## CI

GitHub Actions 工作流（均在发布 Release 时触发）：
- `Release_build_executable_program.yml`：通过 cx_Freeze 构建 Windows x64/ARM64、macOS x64/ARM64 可执行文件。
- `Release_docker_image.yml`：构建并推送 Docker 镜像。
- `Manually_*`：上述工作流的手动触发版本。
- `Delete_untagged_images.yml`：清理未打标签的 GHCR 镜像。

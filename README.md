# Replay Audio Skills & CLI Bridge

[简体中文](README.md) | [English](README.en.md)

轻量级、零第三方依赖的 Python CLI 桥接工具与 Agent Skills 集合，用于通过本地 **Replay**（`replay-server-win.exe`）实现 AI 翻唱推理与素材归档自动化。

## 包含内容

- **`skills/replay-bridge/`**：
  - `scripts/replay_cli.py`：基于 Python 标准库的 CLI 工具，支持自动探测正在运行的 `replay-server-win.exe`（或按需无界面后台拉起）、提交 `/create_song` 任务、轮询 `/song_progress`、导出 `.wav` 成品，并在 Replay 客户端关闭时安全同步历史记录到 `db.json`。
  - `scripts/replay-cli.cmd`：Windows 快捷包装脚本。
  - `SKILL.md`：供 AI Agent 调用的 `replay-bridge` 技能说明。
- **`skills/audio-production/`**：
  - `SKILL.md`：端到端音频翻唱生产流程规范，涵盖工作区初始化、本地曲库检索与多版本/格式校验、联动 `replay-bridge` 批量转换，以及成品人声与伴奏配对归档。
- **`docs/index.html`**：GitHub Pages 静态介绍页（可在仓库 `Settings -> Pages` 中选择 `main` 分支 `/docs` 目录一键发布）。

## 工作流架构

```mermaid
flowchart LR
    A[本地曲库 / 夸克网盘] -->|audio-production 阶段一| B[工作区 源/ 目录<br/>歌名-人声.wav + 歌名-伴奏.wav]
    B -->|replay-bridge batch| C{检测 Replay 后端}
    C -->|客户端已运行| D[复用当前动态端口]
    C -->|未运行| E[无界面拉起 replay-server-win.exe]
    D --> F[POST /create_song<br/>RVC 模型推理]
    E --> F
    F -->|导出 .wav 成品| G[工作区根目录<br/>歌名-人声.wav]
    F -.->|客户端关闭时安全写入| H[(Replay db.json<br/>资源库历史)]
    G -->|audio-production 阶段二| I[自动配对伴奏<br/>歌名-人声 + 歌名-伴奏]
```

## 环境要求

- Windows 系统且已安装 **Replay**（默认自动读取 `%APPDATA%\Replay\com.replay.Replay`，也可通过环境变量 `REPLAY_HOME` 指定自定义路径）。
  - Replay-8.7.2 中文版夸克网盘下载：https://pan.quark.cn/s/18de5c6b7635?pwd=9NSb （提取码：`9NSb`）
- Python 3.10+（仅使用标准库，无需 `pip install`）。

## 快速开始

```powershell
# 1. 检查 Replay 后端服务状态与可用推理设备
python skills/replay-bridge/scripts/replay_cli.py status

# 2. 列出本地可用的歌手模型
python skills/replay-bridge/scripts/replay_cli.py models

# 3. 单首干声转换
python skills/replay-bridge/scripts/replay_cli.py convert `
  --input "path\to\song-vocal.wav" `
  --model your_model_id `
  --out "path\to\output\song-vocal.wav"

# 4. 批量转换目录下所有匹配的干声文件（自动跳过已存在成品）
python skills/replay-bridge/scripts/replay_cli.py batch `
  --dir "path\to\source_dir" `
  --model your_model_id `
  --out "path\to\output_dir" `
  --pattern "*-人声.wav" `
  --skip-existing
```

## 常用参数说明

| 参数 | 默认值 | 说明 |
| :--- | :--- | :--- |
| `--auto-start / --no-auto-start` | `true` | 未检测到服务时自动无界面拉起 `replay-server-win.exe` |
| `--pre-stemmed / --no-pre-stemmed` | `true` | 输入音频为已分离的纯人声干声 |
| `--de-echo / --no-de-echo` | `true` | 开启去回声和混响 |
| `--f0` | `rmvpe` | 音调检测算法（`pm`、`crepe`、`crepe-tiny`、`mangio-crepe`、`mangio-crepe-tiny`、`rmvpe`） |
| `--pitch` | `0` | 人声升降调（半音） |
| `--index` | `0.5` | RVC 索引比率 |
| `--protect` | `0.33` | 辅音保护 |
| `--volume` | `1.0` | 音量包络 |
| `--format` | `wav` | 输出格式（`wav`、`mp3_192k`、`mp3_320k`） |
| `--sync-db / --no-sync-db` | `true` | 当 `Replay.exe` 未运行时自动安全写入 `db.json` 资源库历史 |

## 开源协议

MIT

---
name: replay-bridge
description: Local Replay AI voice conversion CLI bridge skill. Automatically discovers or headless-launches replay-server-win.exe, lists local voice models, runs single or batch vocal conversions, exports wav outputs, and safely syncs history to Replay db.json.
---

# Replay Bridge CLI Skill

本 Skill 通过本地 HTTP API（`replay-server-win.exe` FastAPI 后端）直接驱动 Replay 进行人声转换，无需手动点击客户端界面或手动复制导出文件。

## 工具位置

- Python CLI：`scripts/replay_cli.py`
- Windows 包装命令：`scripts/replay-cli.cmd`

## 工作机制

1. **自动端口探测**：自动查找本机正在运行的 `replay-server-win.exe` 及其监听端口（无论 Replay 客户端是否打开）。
2. **按需无界面拉起**：若 Replay 未运行，默认（`--auto-start`）会在后台无界面启动 `replay-server-win.exe` 并等待 `/health` 就绪（可通过 `--no-auto-start` 关闭）。可通过环境变量 `REPLAY_HOME` 指定自定义 Replay 数据目录（默认自动读取 `%APPDATA%\Replay\com.replay.Replay`）。
3. **资源库历史同步**：默认开启 `--sync-db`，当 `Replay.exe` 未运行时自动将转换记录安全写入 `db.json`（下次打开 Replay 可在左侧资源库看到历史）；若 `Replay.exe` 正在运行则自动跳过以免被内存覆盖。
4. **默认推理参数**：
   - `preStemmed = true`（输入为已分离的干声）
   - `deEchoDeReverb = true`（开启去回声和混响）
   - `f0Method = "rmvpe"`
   - `outputFormat = "wav"`
   - `pitch = 0`、`indexRatio = 0.5`、`consonantProtection = 0.33`、`volumeEnvelope = 1.0`、`device = "cuda"`

## 常用命令

### 1. 检查服务与任务队列状态
```powershell
python scripts/replay_cli.py status
```

### 2. 查询可用歌手模型
```powershell
python scripts/replay_cli.py models --filter <keyword>
```

### 3. 单首人声转换
```powershell
python scripts/replay_cli.py convert `
  --input "<path-to-vocal.wav>" `
  --model <modelId> `
  --out "<path-to-output.wav>"
```

### 4. 批量转换（自动跳过已存在成品）
```powershell
python scripts/replay_cli.py batch `
  --dir "<source-dir>" `
  --model <modelId> `
  --out "<target-dir>" `
  --pattern "*-人声.wav" `
  --skip-existing
```

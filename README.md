# 工地安全帽检测系统

小组课程项目。使用 Python、Ultralytics YOLO 和 OpenCV 检测安全帽佩戴情况。PySide6 桌面端支持实时预览、文件检测、告警处置与统计，FastAPI 提供检测会话和告警接口。使用自备权重即可推理。

## 功能

- 摄像头实时检测，支持开始、暂停、继续和停止。
- 检测图片、文件夹中的图片和本地视频，导出标注图片或无声的标注视频。
- 按疑似违规持续时间生成告警并保存截图。现场语音可启用或试听，视频文件检测只保存告警。
- 查看和筛选历史告警，确认、标记误报、导出 CSV，以及通过回收站恢复或永久清理记录。
- 查看今日告警、待处理数量和近 7 天告警趋势。另有独立的数据转换、校验、训练与评估脚本。

## Windows 快速开始

建议使用 Python 3.12。以下命令从仓库根目录执行。

### 1. 安装依赖

```powershell
py -3.12 -m venv .venv
$python = '.\.venv\Scripts\python.exe'
& $python -m pip install -r yolo_serve/requirements.txt -r yolo_desktop/requirements.txt
```

### 2. 下载推理权重

在 [模型 Releases](https://github.com/leichangyue/safety-helmet-detection/releases/tag/model-v1) 下载 `train-2-20261204-015740-yolo12n-best.pt`，保留文件名并放入 `yolo_serve/models/checkpoints/`。也可用 PowerShell 下载：

```powershell
New-Item -ItemType Directory -Force 'yolo_serve/models/checkpoints' | Out-Null
Invoke-WebRequest -Uri 'https://github.com/leichangyue/safety-helmet-detection/releases/download/model-v1/train-2-20261204-015740-yolo12n-best.pt' -OutFile 'yolo_serve/models/checkpoints/train-2-20261204-015740-yolo12n-best.pt'
```

发布版可直接推理，无需准备训练数据。发布页提供 SHA-256 校验值。

### 3. 启动桌面端

双击 `start-desktop.cmd`，打开「实时值守」并点击开始检测。使用其他权重时，可以在「设置」中选择模型，或者通过 `YOLO_MONITOR_MODEL` 指定文件。自备权重的类别名至少包含 `person`、`head` 和 `safety_helmet`。

```powershell
$env:YOLO_MONITOR_MODEL = 'C:\path\to\helmet-detector.pt'
& $python -B -m yolo_desktop.main
```

「实时值守」默认使用电脑的内置摄像头。可在「设置」启用主机语音并试听。若要在标注图中使用中文，可通过 `YOLO_DETECTION_FONT` 指定本机可用的中文字体，缺少字体时检测标签使用英文。

## Web 与 API

可选的 Vue 3 控制台使用同一个 FastAPI 后端。准备好默认或自定义权重后，在仓库根目录运行：

```powershell
Push-Location yolo_web
npm.cmd ci
npm.cmd run build
Pop-Location
$python = (Resolve-Path .\.venv\Scripts\python.exe).Path
Push-Location yolo_serve
& $python -m uvicorn monitoring.app:app --host 127.0.0.1 --port 8000
Pop-Location
```

浏览器打开 <http://127.0.0.1:8000/>，接口文档位于 <http://127.0.0.1:8000/docs>。桌面端默认自动启动本机服务。若要让桌面和 Web 共享同一个服务，可以在桌面启动前设置 `YOLO_DESKTOP_URL=http://127.0.0.1:8000`。

## 目录与开发

| 位置 | 内容 |
| --- | --- |
| `yolo_serve/scripts/` | 数据转换、数据集校验、模型训练与评估、命令行推理 |
| `yolo_serve/monitoring/` | FastAPI、检测会话、告警存储与语音调度 |
| `yolo_desktop/` | PySide6 界面和桌面启动逻辑 |
| `yolo_web/` | 可选 Vue 3 控制台 |

做训练或数据验证时，将 `yolo_serve/configs/data.example.yaml` 复制为同目录的 `data.yaml`，填入自己的数据集根目录，核对标签类别和顺序。脚本参数可以通过 `--help` 查看。

在项目根目录运行下面的命令可检查告警存储、违规规则以及暂停和模型切换。测试不依赖真实摄像头或权重。

```powershell
$python = (Resolve-Path .\.venv\Scripts\python.exe).Path
Push-Location yolo_serve
& $python -B -m unittest monitoring.test_rules monitoring.test_alerts monitoring.test_controls
Pop-Location
```

本地告警及截图默认保存在 `yolo_serve/monitor_data/alerts.sqlite3`，可通过 `YOLO_MONITOR_DATA` 修改运行目录。请把真实摄像头接入信息保存在本机配置中。

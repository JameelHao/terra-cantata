# 密码锁式滚筒时间轴 v2

年份和季度按数字位独立转动。用户纠正的关键行为是：**2026 Q1 → Q2 时，2026 必须完全静止，只有季度的 1 → 2 转动**。V1 把整行日期一起滚动，已由新版取代。

## 行为与视觉

- 年份四位与季度分别计算。2025 Q4 → 2026 Q1 只滚年份末位 5 → 6、季度 4 → 1；进位跨过 9 → 0 时连续转动。
- 同季度换地点，所有数字保持静止。编辑顺序中的重访可以反向滚动；未知日期显示“日期待定”，不借用相邻地点的日期。
- 滚动使用到站前最多 0.72 秒行进时间，抵达时归位。计数和地名按实际抵达事件更新。
- 小型深色读数窗、暖白数字、弧面压缩及边缘遮罩取代大块浅色晕染背景。固定字母 Q 不滚动。
- 地名与国家/季节排在日期下方；离站后面板收起空白字幕区域，下一站抵达后展开。
- 季节标签读取项目季节轨；日期来自 Visit，不从照片或季度推断实际天气。

## 验证状态

纯 Python 状态测试和 CPU 画面检查已通过，包括 Q1 → Q2 期间年份区域逐像素一致、跨年只变化末位、任意顺序跳帧和空白字幕区收起。CPU 样片复用现有 Cycles 地形及照片缓存。

新版 Blender 适配器已实际渲染关键帧。读数窗采用平滑透明，完全不可见的数字、字幕和计数对象退出渲染，避免叠字、字形破碎与邻位数字噪点。CPU 预览用于快速设计审阅，Blender 图层用于影片。原 V12 和已渲染的 V1 样片保留。

## 模块

| 路径 | 职责 |
| --- | --- |
| `presentation/timeline/quarter_wheel.py` | 有理数时间、章节、抵达事件、独立数字滚筒状态；不依赖图形环境 |
| `presentation/captions/place.py` | 中文、外文及国家/季节文字 |
| `adapters/blender/combination_wheel.py` | 圆柱弧面、固定读数窗、折叠面板与烘焙 |
| `adapters/preview/combination_wheel.py` | 使用同一状态及主题的 CPU 设计预览 |
| `presets/combination-wheel.v2.json` | 新版布局、字体尺寸、颜色与运动时长 |
| `tools/preview_combination_wheel.py` | 复用限定的 V1 缓存生成透明预览图层 |
| `tools/render_quarter_wheel.py` | 根据主题选择 Blender 适配器，生成独立场景与图层 |
| `tools/assemble_quarter_wheel.py` | 合成 MP4，校验规格和完整解码 |
| `tools/check_combination_scene.py` | 检查实际烘焙场景的年份静止、季度旋转、进位、跳帧和隐藏字幕 |

旧适配器和 `presets/quarter-wheel.v1.json` 保留作对照。每次渲染目录都包含输入、字体和代码的内容指纹。状态按任意秒数或帧独立求值，公共帧号从 0 开始，Blender 帧号从 1 开始。

## 本机预览

字体映射放在 Git 忽略的 `.local/presentation-fonts.json`，参照 `examples/local-fonts.example.json`。`serif`、`sans`、`cjk` 为基本角色，`digits` 是可选数字字体，省略时使用 `sans`。TTC 集合可能默认选择第一种字重；可绑定独立的 Regular 字体文件。

```sh
python3 -m pip install -r requirements-design.txt -r requirements-preview.txt
python3 tools/check_contracts.py
python3 -m unittest discover -s tests -v
```

测试包含 15 项状态检查和 4 项可选画面检查。缺少 Pillow 或本机字体映射时，画面检查明确跳过。

CPU 预览命令使用已经审阅的 V1 缓存；输出影片的第 25–35 秒：

```sh
python3 tools/preview_combination_wheel.py \
  --project examples/alps-six-stops/project.json \
  --theme presets/combination-wheel.v2.json \
  --fonts .local/presentation-fonts.json \
  --cached-overlay-manifest artifacts/quarter-wheel-v1/overlay-719d5c78cc97/manifest.json \
  --out artifacts/combination-wheel-v2 --start 25 --end 35
```

`latest.json` 中的 `manifest` 指向本次实际清单。合成时传入清单路径：

```sh
python3 tools/assemble_quarter_wheel.py \
  --manifest artifacts/combination-wheel-v2/cpu-preview-<fingerprint>/manifest.json \
  --output artifacts/combination-wheel-v2/alps-lock-v2-10s-1440p-preview.mp4 \
  --start 25 --end 35
```

该预览会清除 V1 图文帧中的旧 HUD 矩形 `(24,24)-(868,424)`，叠加新版图文，矩形外的照片、字幕等缓存像素继续保留。地形帧完全复用。它仅适用于这一已知缓存，不能当作通用照片或天气合成器；最终版本应从 Blender 场景删除旧对象后生成。

## Blender 验证命令

在允许 Blender 使用本机图形设备的运行环境中，先检查几个关键帧：

```sh
blender -b ~/movie/alps-3d/alps-production-v12-overlay.blend \
  --python-exit-code 1 --python tools/render_quarter_wheel.py -- \
  --project examples/alps-six-stops/project.json \
  --theme presets/combination-wheel.v2.json \
  --fonts .local/presentation-fonts.json \
  --source-overlay ~/movie/alps-3d/alps-production-v12-overlay.blend \
  --source-config ~/movie/alps-3d/assets/production-v12.json \
  --base-status ~/movie/alps-3d/renders/production-v12/base-render-status.json \
  --out artifacts/combination-wheel-v2 --proof-frames 304,313,608,724,776,1045
```

确认新场景画面后，将 `--proof-frames ...` 换为 `--start 25 --end 35` 渲染片段；省略范围则渲染完整 44 秒。只运行一个 Blender 进程。

渲染任务结束后，检查实际烘焙场景：

```sh
blender -b artifacts/combination-wheel-v2/overlay-<fingerprint>/quarter-wheel.blend \
  --python-exit-code 1 --python tools/check_combination_scene.py
```

Blender 命令应直接调用。当前本机会话的已授权前缀能运行该命令；把 shell 日志重定向附在命令后，会落入无法初始化 Metal 的受限执行环境。

## 兼容边界

Blender 兼容适配器要求原始六站内容、照片摘要、镜头时间、帧率与尺寸一致，输入变化时拒绝复用旧世界帧。它保留 V12 的照片几何、照片运动、地图锚点、前景雪和片尾旗子，只删除旧 HUD 与照片下方字幕对象。通用行程编译器、照片模板、浏览器编辑界面仍待实现。

输出视频须匹配分辨率、帧率、帧数，并完整解码成功；画面和运动仍需实际审阅。原始 V12 文件不被覆盖。

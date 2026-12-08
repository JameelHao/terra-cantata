# 滚轮时间轴与地名字幕 v1

这是 presentation 模块的第一个可执行实现。它采用已确认的纵向滚轮方向，用独立 Python 状态计算和 Blender 图文适配器替换 V12 左上角面板。照片模板、通用布局求解器和浏览器编辑界面仍待实现。

## 行为

- 中央刻度固定，上一季度和下一季度缩小、倾斜、淡出；跨季度的移动在到站时结束，默认用最后 0.72 秒行进时间。
- 同季度换地点时，季度不滚动。地名在离站后淡出，下一站抵达后淡入；已到访计数也以抵达时刻为准。
- 中文地名为主，外文地名和国家/季节为辅；季度和年份不重复塞进照片下方。
- 替换旧左上角大面板及照片下方的深色字幕栏。V12 的完整照片、边框、入退场、地图锚点、前景雪、片尾旗子和三维画面继续作为兼容基准。
- 年份、季度来自用户确认的 Visit。精确日期可以归到真实季度；未知日期显示“日期待定”。季节标签读取项目季节轨，不根据季度或照片擅自推断。

## 代码分工

| 路径 | 已实现内容 |
| --- | --- |
| `presentation/timeline/quarter_wheel.py` | 编译输入中的镜头时长、季度章节和抵达事件；按任意时刻/帧求值 |
| `presentation/captions/place.py` | 中文、外文及国家/季节文字内容 |
| `adapters/blender/quarter_wheel.py` | 滚轮透视、字形、柔和底色、字幕透明度和逐帧烘焙 |
| `presets/quarter-wheel.v1.json` | 位置、字号、颜色、弧度、淡入与滚动时长 |
| `tools/render_quarter_wheel.py` | 读取 V12 图文场景，生成隔离的新场景和透明图文帧 |
| `tools/assemble_quarter_wheel.py` | 复用 Cycles 地形帧、合成 MP4、检查规格与完整解码 |

状态计算不依赖上一帧，输入秒数使用 Fraction，帧从 0 开始。只有 Blender 适配器转换为从 1 开始的帧号。改变字体、主题、输入项目或相关 Python 代码会得到新的渲染目录，不混用旧帧。

## 本机运行

先准备字体映射，例如复制 `examples/local-fonts.example.json` 到 Git 忽略的 `.local/presentation-fonts.json`，填入本机字体文件路径。三个角色分别为拉丁衬线、无衬线和中文字体。TTC 集合可能默认选中第一种字重；绑定独立 Regular 字体文件可避免意外使用 Black。字体文件留在本机。

从仓库根目录运行数据与行为检查：

```sh
python3 tools/check_contracts.py
python3 -m unittest discover -s tests -v
```

以下使用现有 `~/movie/alps-3d`，只输出影片第 21–35 秒的图文帧：

```sh
blender -b ~/movie/alps-3d/alps-production-v12-overlay.blend \
  --python-exit-code 1 --python tools/render_quarter_wheel.py -- \
  --project examples/alps-six-stops/project.json \
  --theme presets/quarter-wheel.v1.json \
  --fonts .local/presentation-fonts.json \
  --source-overlay ~/movie/alps-3d/alps-production-v12-overlay.blend \
  --source-config ~/movie/alps-3d/assets/production-v12.json \
  --base-status ~/movie/alps-3d/renders/production-v12/base-render-status.json \
  --out artifacts/quarter-wheel-v1 --start 21 --end 35
```

`latest.json` 记录本次内容指纹及 manifest 的完整路径。把该路径传给合成命令：

```sh
python3 tools/assemble_quarter_wheel.py \
  --manifest "artifacts/quarter-wheel-v1/overlay-<fingerprint>/manifest.json" \
  --output artifacts/quarter-wheel-v1/alps-quarter-wheel-14s.mp4 \
  --start 21 --end 35
```

时间范围统一为 `[start, end)`。不传起止时间则处理完整影片；`--proof-frames 608,724,776,1045` 可只渲染指定的 Blender 帧。只运行一个 Blender 进程即可。

## 兼容边界

当前适配器复用已完成的 V12 世界帧和照片动画，因此要求原始六站的内容、镜头时间、照片摘要、帧率及尺寸一致。输入变化时明确拒绝复用；这不是可任意修改行程的通用渲染器。新的纯 Python 滚轮状态本身支持不同帧率、单站、短移动和重访。

每张图文帧先写临时文件，通过 PNG 头尾和尺寸检查后才发布。输出视频必须匹配分辨率、帧率和帧数，并完整解码成功，才替换目标文件。原始 V12 场景和成片不被覆盖。画面和运动仍需要实际审阅，解码成功本身不代表设计已经定稿。

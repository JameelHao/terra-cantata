# 天气设计：到站后的云幕与照片

保留地图飞行、山间轨迹与到站插旗。**先到达地点，再触发当地云幕，随后露出该地点的照片与天气。** 云层不负责切换地理位置。

用户已认可 A「山行年鉴」的排版和年月日独立转动。最初的 6 秒样片直接切换两个地点的静态背景，丢失了地图飞行；该编排已被用户纠正。旧样片仅作为视觉实验保留。

## 8 秒修正版

取 V12 原片 19.5–27.5 秒，共 192 帧。原始世界帧 469–660 按顺序逐帧使用，速度不变，包含全部“哈尔施塔特 → 新天鹅堡”飞行、轨迹与旗子动画。

| 预览时刻 | 原片时刻 | 画面 |
| --- | --- | --- |
| 0–1.9 秒 | 19.5–21.4 秒 | 哈尔施塔特照片退出，日期保持 2026 / 01 / 25。 |
| 2–4.5 秒 | 21.5–24 秒 | 原镜头沿路线飞往新天鹅堡，前景云幕与照片都不遮挡飞行。 |
| 4.5–5.25 秒 | 24–24.75 秒 | 到站落旗，地名出现，日期开始转到 2026 / 02 / 01。 |
| 5.25 秒起 | 24.75 秒起 | 到站后等 0.75 秒，左右三维云团才进入。 |
| 约 5.98–6.25 秒 | 25.48–25.75 秒 | 云中显现新天鹅堡照片，下面的地图始终是新天鹅堡。 |
| 约 7.03–8 秒 | 26.53–27.5 秒 | 主云团散开，照片恢复清晰，继续飘细雪。 |

日期约在预览 5.3 秒归位，2026 的数字保持静止；德国降雪采用用户明确确认的信息。云幕相对上一版加快到约 2 秒，适应现有到站停留。

## 模块边界

| 文件 | 职责 |
| --- | --- |
| `src/terra_cantata/weather/arrival.py` | 绑定 `place.arrived`，校验到站、云幕、照片揭示和离站的顺序；不控制地图镜头。 |
| `src/terra_cantata/weather/cloud_passage.py` | 云团移动和雪的强度，支持随机定位时刻。 |
| `src/terra_cantata/adapters/blender/cloud_passage.py` | 三层体积云、灯光、相机和三维雪花。 |
| `presets/cloud-arrival.v2.json` | 到站后延迟、照片揭示时刻、云团速度和降雪依据。 |
| `tools/prepare_arrival_review.py` | 读取原镜头时刻与照片 EXIF，生成片段和日期配置。 |
| `tools/render_cloud_passage.py` | 单 Blender 进程、按内容编号的输出、断点续渲。 |
| `tools/render_almanac_motion.py` | 只渲染变化的日期数字状态，年份不动。 |
| `tools/assemble_cloud_passage.py` | 逐帧使用原世界画面，叠加透明排版、日期与到站天气，检查完整飞行。 |

透明图文层由 `Studies.almanac_layers()` 绘制，沿用已选字体、照片留边和尺寸。图文层不包含世界背景，照片显现时不会替换地图。其排版与之前 A 方案逐像素比较一致。旧的 `cloud-passage.v1.json` 仅作原始外观实验保留。

## 运行

本机须有 `.local/asset-bindings.json`、V12 原始世界帧和 A 方案数字素材。首次准备数字可运行 `python3 tools/prepare_almanac_motion.py`，之后依次执行：

```sh
python3 tools/prepare_arrival_review.py
blender -b --factory-startup -P tools/render_cloud_passage.py -- --preset presets/cloud-arrival.v2.json --out artifacts/cloud-arrival-v2/weather
blender -b --factory-startup -P tools/render_almanac_motion.py -- --spec artifacts/cloud-arrival-v2/date-spec.json
python3 tools/assemble_cloud_passage.py
python3 -m unittest discover -s tests -q
```

两个 Blender 命令顺序运行。原片 Cycles 世界画面沿用缓存；云雪采用 EEVEE 体积光，原生 1280 × 720，最终图文和地图为 2560 × 1440、24 fps。没有重新计算云投射到地形的阴影。

输出 `artifacts/cloud-arrival-v2/alps-arrival-cloud-8s-1440p.mp4`。同名 JSON 记录每一帧的原始世界帧编号及摘要、天气帧编号、照片透明度、日期和天气版本，以及完整解码与黑屏检查。

本机播放：<http://localhost:3002/api/projects/alps-loop/preview/assets/alps-arrival-cloud-8s-1440p.mp4>。

验证：35 项测试通过，60 帧地点间飞行全部保留，飞行中没有前景云幕或照片；年份图像始终不变。192 帧视频完整解码通过，无黑屏。编码后抽查飞行、落旗、云幕与照片画面，顺序正确。

这次是修正编排的 8 秒片段。原始 44 秒正式影片没有被替换，完整路线的照片、天气集成仍需接入同样的到站事件。

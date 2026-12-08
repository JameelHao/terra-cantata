# 2D 设计与 3D 空间交错

后续反馈：用户纠正了本页 V2 的动画顺序，要求先 2D 转场、后加入新天气的 3D，并按源／目标天气设计完整动画集。本页作为沙盘云恢复的技术记录；新的模块抽象和动作配方见[天气编排器](weather-composer.md)。

所有实现以[天气效果的统一设计要求](weather-design.md)为准。第一版误选没有局部天气的 V11.2 世界底图，遗漏了沙盘上漂浮的小云。V2 已恢复 V12 的原生场景天气，并让镜头前云幕更早退开，留出照片与沙盘云共同可见的时间。该修正通过技术与抽帧检查，但动画编排未获用户认可。

当前方向是 AE 式 2.5D 合成：保留 A「山行年鉴」的照片、文字设计，把照片放进原来的立体云团之间。只增加云的透明度或数量不能解决层次问题，需要同时建立遮挡顺序、透视和速度差。

## 从后到前

| 层 | 表现 |
| --- | --- |
| Cycles 地图与沙盘天气 | 保留原相机飞行、路线、到站旗子，以及 V12 中两团漂浮小云和低处薄雾。它们存在于原地形场景中。 |
| 2D 光效 | 云散开时才渐入轻微暖光，作为版式和气氛的一部分。 |
| 远景、中景体积云 | 复用已认可云幕的形状、密度、厚度、距离和布光，位于照片后面。 |
| 透视照片层 | 同一照片和象牙白留边，放到 Blender 相机空间中的平面上，小幅转正并向前推进。 |
| 近景体积云 | 沿用原来的两组近云，掠过画框和照片前面，形成局部遮挡。 |
| 2D 字幕与日期 | 保持屏幕内清楚、稳定的编辑设计，只转动变化的日期数字。 |

云仍是 Blender 原生体积材质，由相机实际投影并渲染。照片的内容是二维印刷图像，但其平面在三维空间中运动。独立通道最后合成，不把所有云统一压在照片上面。

## 当前样片

马焦雷湖 6 秒片段，原片 34–40 秒，原始世界帧 817–960 连续播放。2.2 秒到站，3 秒开始镜头前天气；3.45–3.85 秒照片显现。照片后方的云与画框前的云同时可见；约 4.61 秒大云退开，保留照片、原生沙盘云和轻微日光。沙盘天气沿用原 V12 的入退场，在片尾随原天气包络消散。

镜头前云的形状、体积和密度保持原设计，只把通行时长缩短约 0.62 秒。2D 提亮增益由 1.14 降到 1.07，保留山体和小云的明暗。照片、字体与只转动变化数字的日期继续沿用已选设计。

这次专门验证层次关系，暂不同时扩展多个天气版本。上一轮晴天、晴间多云的小云与薄雾方案因层次不足被用户否定，仍保留为历史设计记录。原先认可的新天鹅堡云幕成片不变。

## 文件与生成

准备和合成都会核对世界缓存、场景审计及目的地原生云对象；误选无云底图会直接失败。成片还检查沙盘云的实际像素，避免图层存在却被遮挡。

- `presets/layered-arrival.v2.json`：引用原云幕，选择含原生天气的世界底图，定义较短的云幕、照片深度和 2D/3D 合成顺序。
- `tools/prepare_layered_review.py`：绑定 V12 天气，分配原有六组镜头云，生成前后两套渲染输入与照片版式纹理。
- `src/terra_cantata/weather/world.py`：核对世界缓存来自带有该地点原生云的场景。
- `src/terra_cantata/presentation/photos/card_motion.py`：照片出现、透视转动、向前推进与停稳的运动状态。
- `tools/render_photo_card.py`：同一透视相机中的照片平面，独立以中性色彩渲染，保留照片原有颜色。
- `src/terra_cantata/adapters/preview/layered.py`：把照片放在后景云和近景云之间。
- `tools/assemble_cloud_passage.py`：验证通道的相机与时刻一致、原路线完整，以及照片前后确实同时出现云。
- `tools/review_terrain_weather.py`：从 MP4 抽帧，比较两个小云区域与有云／无云世界帧，验证原生云在照片旁实际可见。

```sh
python3 tools/prepare_layered_review.py
blender -b --factory-startup -P tools/render_cloud_passage.py -- --preset artifacts/terrain-weather-v2/background-spec.json --out artifacts/terrain-weather-v2/background
blender -b --factory-startup -P tools/render_cloud_passage.py -- --preset artifacts/terrain-weather-v2/foreground-spec.json --out artifacts/terrain-weather-v2/foreground
blender -b --factory-startup -P tools/render_photo_card.py -- --spec artifacts/terrain-weather-v2/card-spec.json
blender -b --factory-startup -P tools/render_almanac_motion.py -- --spec artifacts/terrain-weather-v2/date-spec.json
python3 tools/assemble_cloud_passage.py --review artifacts/terrain-weather-v2/review-spec.json --output artifacts/terrain-weather-v2/alps-terrain-weather-v2-6s-1440p.mp4
python3 tools/review_terrain_weather.py
```

所有 Blender 命令顺序运行。云通道原生 1280 × 720；透视照片、文字与地图为 2560 × 1440，24 fps。照片通道仅渲染不同姿态，其余时刻复用停稳后的图像。

本次日期输入与前版一致，实际生成时通过 `--date-manifest artifacts/layered-weather-v1/blender-8c98011f6abf/manifest.json` 复用了已校验日期帧，省去重复渲染。像素检查依赖 `requirements-preview.txt`。

验证：47 项测试通过；53 帧原始飞行连续保留；年份始终不动；144 帧 MP4 完整解码通过，无黑屏。照片前后云同时存在的有效时刻有 10 帧。抽查 2.75、4.75、5.25 秒的两处沙盘小云，六处成片像素检查全部通过，并人工查看六张编码后画面。

沙盘天气沿用 V12 的实际 Cycles 场景光影。镜头前后的新增云仍是独立体积通道，有体积光和自阴影；它们与原山体之间的深度遮挡和跨通道投影尚未重新计算。原正式 44 秒整片尚未替换。

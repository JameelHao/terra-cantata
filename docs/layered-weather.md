# 2D 设计与 3D 空间交错

所有实现以[天气效果的统一设计要求](weather-design.md)为准。2026-12-08 用户指出，本页样片遗漏了沙盘上漂浮的 3D 云：准备脚本选择了没有局部天气的 V11.2 世界底图。照片前后的云通道不能替代地形场景内的云，当前样片仍待修正，未获视觉认可。

当前方向是 AE 式 2.5D 合成：保留 A「山行年鉴」的照片、文字设计，把照片放进原来的立体云团之间。只增加云的透明度或数量不能解决层次问题，需要同时建立遮挡顺序、透视和速度差。

## 从后到前

| 层 | 表现 |
| --- | --- |
| Cycles 地图与沙盘天气 | 应保留原相机飞行、路线、到站旗子及地形场景内的三维天气。当前样片漏掉沙盘云，待恢复。 |
| 2D 光效 | 云散开时才渐入轻微暖光，作为版式和气氛的一部分。 |
| 远景、中景体积云 | 复用已认可云幕的形状、密度、厚度、距离和布光，位于照片后面。 |
| 透视照片层 | 同一照片和象牙白留边，放到 Blender 相机空间中的平面上，小幅转正并向前推进。 |
| 近景体积云 | 沿用原来的两组近云，掠过画框和照片前面，形成局部遮挡。 |
| 2D 字幕与日期 | 保持屏幕内清楚、稳定的编辑设计，只转动变化的日期数字。 |

云仍是 Blender 原生体积材质，由相机实际投影并渲染。照片的内容是二维印刷图像，但其平面在三维空间中运动。独立通道最后合成，不把所有云统一压在照片上面。

## 当前样片

马焦雷湖 6 秒片段，原片 34–40 秒，原始世界帧 817–960 连续播放。2.2 秒到站，3 秒开始天气；3.65–4.15 秒照片显现。照片后方的云与画框前的云可以同时看见。云散开后保留照片和轻微日光。

这次专门验证层次关系，暂不同时扩展多个天气版本。上一轮晴天、晴间多云的小云与薄雾方案因层次不足被用户否定，仍保留为历史设计记录。原先认可的新天鹅堡云幕成片不变。

## 文件与生成

以下命令记录当前样片的生成方式；脚本中的 V11.2 底图选择尚未修复，直接重跑仍会遗漏沙盘天气。

- `presets/layered-arrival.v1.json`：引用原云幕，定义云的分组、照片深度和 2D/3D 合成顺序。
- `tools/prepare_layered_review.py`：分配原有六组云，生成前后两套渲染输入与照片版式纹理；不降低原云体密度或厚度。
- `src/terra_cantata/presentation/photos/card_motion.py`：照片出现、透视转动、向前推进与停稳的运动状态。
- `tools/render_photo_card.py`：同一透视相机中的照片平面，独立以中性色彩渲染，保留照片原有颜色。
- `src/terra_cantata/adapters/preview/layered.py`：把照片放在后景云和近景云之间。
- `tools/assemble_cloud_passage.py`：验证通道的相机与时刻一致、原路线完整，以及照片前后确实同时出现云。

```sh
python3 tools/prepare_layered_review.py
blender -b --factory-startup -P tools/render_cloud_passage.py -- --preset artifacts/layered-weather-v1/background-spec.json --out artifacts/layered-weather-v1/background
blender -b --factory-startup -P tools/render_cloud_passage.py -- --preset artifacts/layered-weather-v1/foreground-spec.json --out artifacts/layered-weather-v1/foreground
blender -b --factory-startup -P tools/render_photo_card.py -- --spec artifacts/layered-weather-v1/card-spec.json
blender -b --factory-startup -P tools/render_almanac_motion.py -- --spec artifacts/layered-weather-v1/date-spec.json
python3 tools/assemble_cloud_passage.py --review artifacts/layered-weather-v1/review-spec.json --output artifacts/layered-weather-v1/alps-layered-cloud-photo-6s-1440p.mp4
```

所有 Blender 命令顺序运行。云通道原生 1280 × 720；透视照片、文字与地图为 2560 × 1440，24 fps。照片通道仅渲染不同姿态，其余时刻复用停稳后的图像。

这是一套分通道的 2.5D 设计预览。各云层内有原生体积光和自阴影，但没有重新计算跨通道的云光照、云投到原地形上的阴影，或让新云与原山体进行深度遮挡。原正式整片尚未替换。

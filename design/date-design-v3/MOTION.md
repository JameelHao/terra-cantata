# A「山行年鉴」日期转动样片

用户已选择方案 A，并要求转动动画。当前已完成一段 **8 秒、2560 × 1440、24 fps** 的 Blender 日期动效样片；保留 Fraunces、霞鹜文楷、留白与照片边框。

样片使用三张已有的地形画面作为构图底图，地图之间做叠化；日期的转动来自实际 Blender 场景。它是日期与照片联动的效果样片，不是完整路线的重新渲染。正式片尚未替换。

## 样片内容

| 时间 | 内容 |
| --- | --- |
| 0–2.2 秒 | 萨尔茨堡，2026.01.24 |
| 2.2–3.0 秒 | 日的个位 4 → 5；对应画面切换到哈尔施塔特 |
| 3.0–5.2 秒 | 哈尔施塔特，2026.01.25 |
| 5.2–6.0 秒 | 月的个位 1 → 2，日期 25 → 01；切换到新天鹅堡 |
| 6.0–8.0 秒 | 新天鹅堡，2026.02.01 |

年月日分为八个独立数字槽位。旧字沿圆弧向上转出，新字从下方转入；字面在横轴上倾斜，靠近边缘时压扁、变淡。每次总转场 0.8 秒，多位同时改变时错开 0.025 秒。保持原字体的比例，但数字槽位宽度固定，出现窄数字 1 时旁边的数字不会被挤动。

沿用密码锁的独立滚筒逻辑，不增加机械外壳。时间跨度很大时直接从原数字转到目标数字，不展示一串虚构的中间日期。

## 实现边界

- `presentation/photos/metadata.py`：从原片读取 EXIF 日期，保留时区缺失状态。
- `presentation/timeline/date_wheel.py`：独立于 Blender 的精确日期状态，支持逐帧或随机时间求值；非精确日期拒绝进入该演示编译器。
- `tools/prepare_almanac_motion.py`：校验照片摘要，生成 A 的无日期底图与高分辨率数字字形。
- `tools/render_almanac_motion.py`：在 Blender 中用带透明字形的平面绕独立圆柱轴转动，保存完整 192 帧关键帧场景；渲染 41 个不同的日期状态并复用静止状态。
- `tools/assemble_almanac_motion.py`：合成排版底图、日期与照片叠化，检查静止数字的像素一致性并导出 MP4。

这轮先验证样片中的三个准确日期。把精简日期状态接入完整 44 秒路线、六站照片显隐及片尾，是下一步整片集成工作；没有把本次 8 秒样片时刻误当作真实路线时刻。

## 运行

```sh
python3 tools/prepare_almanac_motion.py
blender -b --factory-startup -P tools/render_almanac_motion.py -- --spec artifacts/almanac-motion-v1/spec.json
```

读取 `artifacts/almanac-motion-v1/latest.json` 中的 `manifest` 路径，传入：

```sh
python3 tools/assemble_almanac_motion.py --manifest <manifest路径> --output artifacts/almanac-motion-v1/alps-almanac-date-roll-8s-1440p.mp4
```

本机播放：<http://localhost:3002/api/projects/alps-loop/preview/assets/alps-almanac-date-roll-8s-1440p.mp4>。

## 验证结果

- 27 项行为与像素测试通过，包含新增 8 项精确日期测试。
- Blender 日期通道所有不同状态的年份裁切只有 **1 种像素结果**。
- `24 → 25` 期间月份、日的十位各只有 **1 种像素结果**；日的个位有 **19 个不同的转动姿态**。
- 成片 192 帧完整解码通过，没有黑屏区间；抽取了编码后的转动序列作目视检查。
- 原片、原始季度行程、V12 地形与正式视频均未改写。

输出摘要：`6ea9927a68ba688e71082674315387ca01d280f933494e88569dcf468cee0783`。

# 晴天与晴间多云

本页是已被用户否定的历史设计实验，不能作为后续天气实现标准。所有天气现在统一遵循[3D 场景与 2D 叠加的多层设计要求](weather-design.md)；下述 V11.2 底图不包含 V12 的沙盘云，不能沿用它来替代应保留的场景天气。

用户已认可新天鹅堡的到站云幕。新的两种天气继续使用同一顺序：**沿路线飞行 → 到站落旗 → 当地天气进入 → 照片显现**。

| 天气 | 到站后的画面 | 照片配合 |
| --- | --- | --- |
| 晴天 | 边缘极薄的雾散去，左上方日光柔和地增强，保留山体已有的明暗。 | 日光增强时照片渐显，不遮满画面。 |
| 晴间多云 | 三团小云在不同距离掠过画面边缘，柔和云影和日光轻微起伏。 | 中央保持通透，照片出现后仍能读清主体。 |
| 降雪 | 保留已认可的左右包围式云幕，云散开后留下细雪。 | 云中揭示当地照片。 |

晴天方案不需要明显的太阳图案或强烈光斑。晴间多云通过云团视差、柔和光线变化来表达天气，避免把照片长时间遮住。

## 同镜头比较

两版使用马焦雷湖的同一段原始镜头、照片、日期与照片时刻，取原片 34–40 秒，6 秒、24 fps、144 帧。2.2 秒到站，3 秒开始天气，3.45–3.95 秒照片渐显。日期从 2026 / 05 / 16 转到 17，年月保持不动。

底图使用 V11.2 中尚未叠加 V12 局部云层的 Cycles 帧，避免晴天方案残留另一种天气。保持原始相机、路线、旗子和季节，逐帧连续播放。

- `presets/sunny-arrival.v1.json`：晴天，边缘薄雾退出，缓慢增加日光。
- `presets/partly-cloudy-arrival.v1.json`：晴间多云，小云团沿边缘移动，不产生降雪。
- `src/terra_cantata/adapters/preview/daylight.py`：光感与柔和云影的合成预览。
- `tools/prepare_arrival_review.py`：支持选择地点、天气预设及原始镜头范围。
- `tools/compare_weather_reviews.py`：核对两版世界帧和照片时刻一致，再生成同步对照。

三维云使用 Blender EEVEE 独立渲染；地图是已有 Cycles 画面。**本轮日光增益和移动云影属于合成示意，尚未重新计算云影沿真实山体起伏的遮挡。** 正式整合时，天气仍绑定到站事件，将云的方向与 Cycles 灯光、地形投影对应起来。

## 运行

以下以晴天为例；晴间多云将预设改成 `partly-cloudy-arrival.v1.json`，输出目录改成 `partly-cloudy`。

```sh
python3 tools/prepare_arrival_review.py --preset presets/sunny-arrival.v1.json --clip-id clip-lake-maggiore --source-start 34 --base-version production-v11-2 --out artifacts/fair-weather-v1/sunny
blender -b --factory-startup -P tools/render_cloud_passage.py -- --preset presets/sunny-arrival.v1.json --out artifacts/fair-weather-v1/sunny/weather
blender -b --factory-startup -P tools/render_almanac_motion.py -- --spec artifacts/fair-weather-v1/sunny/date-spec.json
python3 tools/assemble_cloud_passage.py --review artifacts/fair-weather-v1/sunny/review-spec.json --output artifacts/fair-weather-v1/sunny/alps-sunny-arrival-6s-1440p.mp4
```

完成第二版后，输出名为 `partly-cloudy/alps-partly-cloudy-arrival-6s-1440p.mp4`，再执行 `python3 tools/compare_weather_reviews.py`。所有 Blender 渲染顺序运行。

对照为 `artifacts/fair-weather-v1/alps-fair-weather-comparison-6s.mp4`，2560 × 800，两边同步播放。两部独立样片各为 2560 × 1440。天气是设计选项示例，不替代照片时间和真实天气记录；德国仍保留已确认的降雪。

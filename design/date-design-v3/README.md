# 年月日、照片与字体：第三轮设计

状态：**用户已选择 A「山行年鉴」，并已完成日期转动样片**。播放与实现说明见 [MOTION.md](MOTION.md)。以下保留三套静态方案的比较依据。v2 的独立数字行为通过验证，但其机械面板和字体被用户否定；不把技术验收当成视觉方案获准。

静态研究把六张真实照片、照片原始拍摄日期与现有 Blender 地形放在同一画面上比较。生成 18 张 2560 × 1440 JPG 和一个本地切换页。随后已将 A 的日期转动接入独立 Blender 样片；正式影片仍待集成。

## 三个方向

| 方向 | 字体与版式 | 取舍 |
| --- | --- | --- |
| A 山行年鉴（建议方向） | Fraunces 数字与斜体地名、霞鹜文楷中文、象牙白照片留边；年月小、日期大 | 有旅行札记的气质，日历数字容易识别。当前是照片展示时的展开版式；地图行进时需要收小。 |
| B 山野坐标 | Space Grotesk 完整日期、细线和朱红标记、直接展示照片 | 日期最清楚，风格偏信息设计。 |
| C 光的底片 | Bodoni Moda 粗细对比与斜体地名、暖白文字、深色背景 | 适合强调照片与地名，但暗色处理会减弱地形亮部，应与用户喜欢的浅色地形比较。 |

所有照片保持原始宽高比。长地名限制宽度并缩字；新天鹅堡与竖幅都灵已经单独检查。方案 A 的浅色处理与 C 的压暗是整幅设计稿的临时处理，不代表重新给 Blender 世界布光。

## 日期依据

| 照片 | 相机记录日期 | 原始时间 |
| --- | --- | --- |
| 科莫 | 2025-12-07 | 23:02:33 |
| 萨尔茨堡 | 2026-01-24 | 21:40:58 |
| 哈尔施塔特 | 2026-01-25 | 17:13:45 |
| 新天鹅堡 | 2026-02-01 | 20:39:06 |
| 都灵 | 2026-05-16 | 22:21:12 |
| 马焦雷湖 | 2026-05-17 | 18:15:26 |

依据均为原片 `EXIF.DateTimeOriginal`，六个日期均与用户给定季度相符。原片 SHA-256 在生成时与项目登记值核对，证据在 [photo-dates.json](photo-dates.json)。六张照片都没有 `OffsetTimeOriginal`；这里只采用相机记录的日历日期，不推断时区、不用下载或文件修改时间替代。

日期属于照片资产，不能凭一张照片推断整个到访的起止日期。现有 `project.json` 的季度级到访记录和 V12 镜头基线保持原状。后续照片模块应增加可追溯的 `captured_at` / `capture_date`，并允许用户纠正相机日期。缺失原始日期时回退到已确认的精度，不自动补出某月某日。

## 动效约束

- 年、月、日分开排版，每个数字有固定槽位；改变的数字才移动，未变数字和分隔符保持位置与透明度。
- `2026.01.24 → 2026.01.25` 只改变日的个位；`2025.12.07 → 2026.01.24` 只改变实际不同的位。
- 借用密码锁的独立滚筒逻辑，但取消厚重外壳、玻璃亮边和重复的大面板。当前样片把转动与归位放在 0.8 秒内，方便辨认字面的倾斜和曲线运动。
- 跨越很久的两次旅行直接切换到目标日期，不快速数过中间所有日期。
- 地图行进时只保留左上的精简年月日；照片出现时展开地名和照片说明。大地名不应一直占据地图。
- 已新增独立日期状态编译器和照片元信息读取模块，不把已有季度滚筒强行改成任意字符串。日期动画可随机定位到帧。

## 参考研究

- [Studio Faculty / Cereal City Guides](https://www.studiofaculty.com/work/cereal-city-guides/)：参考其旅行刊物的照片比例、留白与固定信息位置。没有复制原稿或使用其专有字体。
- [Studio Faculty / Cereal Magazine](https://www.studiofaculty.com/work/cereal-magazine/)：参考文字层级、衬线与无衬线的分工及摄影优先的版面。
- [Pangram Pangram / Editorial New](https://pangrampangram.com/products/editorial-new)：作为富有表现力的衬线和斜体参考，未下载、未用于本稿。
- [Fraunces](https://fraunces.undercase.xyz/)：实际用于 A。显眼数字保留有个性的笔形，使用 optical size 72、weight 400、softness 25、wonky 1。
- [Space Grotesk](https://github.com/floriankarsten/space-grotesk)：实际用于 B 与辅助信息。
- [Bodoni Moda](https://github.com/google/fonts/tree/main/ofl/bodonimoda)：实际用于 C，使用 weight 400、optical size 48。
- [霞鹜文楷](https://github.com/lxgw/LxgwWenKai)：三稿中文使用 Regular，给地名少量手写题字感。

下载来源和本次字体文件摘要在 [font-sources.json](font-sources.json)。字体文件与参考图只保存在本机忽略目录；原片和生成稿也不进入代码仓库。

## 生成与查看

需要 `requirements-preview.txt` 的 Pillow、本机 `.local/asset-bindings.json`、V12 已缓存的基础地形帧，以及 `.local/date-design/fonts/` 中的六个字体文件（来源和文件名见 font-sources.json）。

```sh
python3 tools/design_date_studies.py
```

输出 `artifacts/date-design-v3/date-design-v3.html`，可以直接在浏览器打开；相邻的 18 张 JPG 必须保留在同一目录。点击 A / B / C、切换照片、三稿对比、放大查看；键盘 1 / 2 / 3 切换风格，左右键切换地点。

本机预览入口：<http://localhost:3002/api/projects/alps-loop/preview/assets/date-design-v3.html>。该入口只是借用已经运行的本地文件服务，不改变 Blender 制作框架。

验证：六份照片摘要及拍摄日期已核对，18 张画布尺寸与文字边界检查通过，代表性横幅、竖幅、长地名画面已目视检查。浏览器页面进行脚本语法和资源访问检查；本环境的 headless Chrome 启动退出，未作浏览器自动化交互验收。

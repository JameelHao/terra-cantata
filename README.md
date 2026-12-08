# Terra Cantata · 大地咏歌

让山川成为舞台，让旅途成为乐章。

把旅行地点、照片和时间线，制作成有地形、季节、天气和镜头运动的 Blender 旅行影片。

当前已建立架构与数据契约，并实现**独立数字滚筒时间轴与中外文地名字幕**。用户已选择 A「山行年鉴」排版，并完成[基于照片 EXIF 年月日的 8 秒转动样片](design/date-design-v3/MOTION.md)：仅改变的数字在 Blender 中转动，年份、月份与其他未变数字保持固定。六站完整线路已输出约 61 秒的 1440p 影片，并完成 44 秒独立天气转换合集。浏览器编辑器、服务端与其他场景的通用适配仍待实现。

**最新代码已将聚云、拨云与空间退场接回完整六站行程**：保留逐帧飞行、沿地形移动的短尾路线、到站旗子、照片、日期和结尾全景。85 项测试及六站 Blender 场景检查通过；本次按要求先提交代码，**新版完整 MP4 尚未重渲染**。16 秒固定机位云研究仅用于动作设计，不是完整线路影片。

代码仓库：[JameelHao/terra-cantata](https://github.com/JameelHao/terra-cantata)。已有工作副本通过 Git 同步，初始化脚本不覆盖旧副本中的不同提交。

天气模块已有[保留地图飞行的 8 秒到站效果样片](docs/cloud-passage.md)：先沿路线飞到地点并落旗，再进入左右体积云，露出当地照片与细雪。日期按到站事件独立转动，云幕下保持同一地点。

天气已抽成独立的[可插拔编排模块](docs/weather-composer.md)：10 类效果、5 种持续天气、8 类有向转换动作，覆盖 20 个天气转换方向。核心按“2D 先导 → 3D 变化 → 持续天气”输出逐帧计划；照片是可选的展示信号接收方。注册、替换、禁用与编排，以及 10 类效果的 Blender/Cycles、2D 处理器已接入。[完整影片与天气合集的运行说明](docs/weather-rendering.md)包含模块边界、渲染命令和质量说明。

所有天气继续遵循[3D 与 2D 多层设计要求](docs/weather-design.md)。此前[6 秒分层天气样片](docs/layered-weather.md)修复了沙盘云缺失，但其动画顺序已被用户纠正，保留为技术参考；晴天停留的新要求是持续的 2D 光束与沙盘小型 3D 云。

第一版按本机运行设计：浏览器负责编辑，Python 管理项目与任务，Blender 负责三维画面，FFmpeg 负责成片。默认同一时间只运行一个 Blender 渲染任务。

项目目录名为 `terra-cantata`，Python 包骨架位于 `src/terra_cantata`。Terra Cantata 的寓意是把大地上的旅行编成乐章。

## 建立本机与 GitHub 项目

在已登录 GitHub CLI 的终端中运行：

```sh
python3 tools/setup_repository.py --dry-run
python3 tools/setup_repository.py
```

脚本默认把当前已提交项目复制到 `~/codes/terra-cantata`，创建私有仓库 `JameelHao/terra-cantata`，推送 `main` 并核对远程提交。已有目录或远程仓库包含不同内容时会停止，不覆盖。个人素材映射只复制到本机，不进入 Git。

## 从哪里看

- [应用架构与模块边界](docs/architecture.md)
- [照片、字幕与成片时间轴模块](src/terra_cantata/presentation/README.md)
- [滚轮时间轴的行为、运行命令与兼容边界](docs/quarter-wheel.md)
- [年月日、照片与字体的三套设计稿](design/date-design-v3/README.md)
- [左右进入的三维云幕与细雪设计](docs/cloud-passage.md)
- [所有天气共用的 3D、2D 多层设计要求](docs/weather-design.md)
- [可插拔天气模块与有向转换动画集](docs/weather-composer.md)
- [完整天气渲染、六站影片与验证](docs/weather-rendering.md)
- [2D 与 3D 云团的聚拢、拨开和空间退场](docs/cloud-choreography.md)
- [从现有 V12 迁移的步骤与验收标准](docs/migration.md)
- [项目数据契约](contracts/project.schema.json)
- [阿尔卑斯六站示例](examples/alps-six-stops/project.json)
- [示例对应的 V12 镜头时刻](examples/alps-six-stops/expected-cues.json)
- [浅色浮雕风格草案](presets/alps-relief.v1.json)

## 核心关系

```mermaid
flowchart LR
    A[行程与素材] --> B[影片编排]
    B --> C[确定的镜头与帧计划]
    C --> D[Blender 场景与图文]
    D --> E[分段缓存与渲染]
    E --> F[合成、校验、MP4]
```

真实旅行日期与影片播放时刻分别保存。一个地点可以多次到访，一个到访可以关联多张照片，一份行程可以剪成多个影片。季节控制全球和地区地表；当地天气绑定到访，并通过镜头事件与照片、光线、旗子风向联动。

## 第一版使用方式

导入照片 → 排列地点和季度 → 选择照片、天气与镜头时长 → 看构图预览 → 渲染指定片段 → 导出整片。

编辑页由地点列表、中央预览、右侧参数面板和底部时间线组成。构图预览可以立即更新；用于验收光影的画面来自 Blender 渲染。

## 检查设计数据

安装 `requirements-design.txt` 中的设计校验依赖后运行：

```sh
python3 tools/check_contracts.py
```

此命令只检查数据契约、引用关系、天气依据及六站的镜头时刻，不启动 Blender，也不生成视频。示例按当前 V12 对齐：44 秒、24 fps、1056 帧；科莫 → 萨尔茨堡 → 哈尔施塔特 → 新天鹅堡 → 都灵 → 马焦雷湖。

本机素材已绑定后，新版流水线命令：

```sh
python3 -m unittest discover -s tests -q
python3 tools/build_weather_film.py --prepare-only
python3 tools/build_weather_film.py --dry-run
# 实际渲染时运行；按顺序使用单个 Blender worker
python3 tools/build_weather_film.py --skip-prepare
```

默认输出 `artifacts/weather-complete-v2/`；旧 `weather-complete-v1/` 保留。`--prepare-only` 和 `--dry-run` 不启动 Blender。素材前置条件和可选天气合集见[渲染说明](docs/weather-rendering.md)。

仓库保存代码、契约、预设和素材元信息。个人照片、地形数据、Blender 文件、渲染帧和成片位于独立工作目录；本机素材映射放在 Git 忽略的 `.local/asset-bindings.json`。

## 实现顺序

年月日滚轮、照片卡、六站宿主与独立天气处理器已接入可恢复的渲染流水线。后续工作是其他地形场景的适配、通用布局与本机编辑界面，再根据真实照片和日期扩展 19 站行程。

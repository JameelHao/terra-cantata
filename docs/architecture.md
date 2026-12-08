# 应用架构草案

状态：设计 v0.1，默认本机可视化应用。滚轮时间轴、地名字幕及 V12 图文兼容适配器已有首个实现，其余内容仍按下文分阶段落实。

## 产品与范围

用户编辑旅行内容和画面表现，应用生成可预览、可续渲、可复现的旅行影片。第一版围绕当前六站 V12 的效果，支持更换行程、照片、镜头时长、季节、天气、旗子和路线样式。长期可复用到其他地区；地形覆盖与素材质量需要逐地区核验。

当前 19 站真实行程和当前六站影片是不同对象。示例只覆盖已完成的六站，后续导入其他到访记录时不会自动把它们全部放入影片。

第一版使用一个仓库、一个本机服务和一个串行 Blender worker。多人协作、远程渲染与桌面安装包作为后续扩展。

## 两条时间线

| 对象 | 保存的内容 | 示例 |
| --- | --- | --- |
| Place 地点 | 经度、纬度、海拔与地理名称 | 新天鹅堡 |
| Visit 到访 | 地点引用、真实时间精度、人工顺序、照片、天气证据 | 2026 Q1 到访新天鹅堡 |
| Asset 素材 | 内容摘要、尺寸、来源、权限与本机文件映射 | 一张城堡原图 |
| Sequence 影片 | 选择哪些到访、如何排序、画面规格与风格 | 44 秒六站影片 |
| Clip 镜头段 | 到站运动、停留、照片展示、退场的时长与覆盖设置 | 24 秒到达、24.5 秒出照片 |
| SeasonTrack 季节轨 | 全球季节状态及事件之间的插值 | 都灵行进段由冬到春 |
| RenderJob 渲染任务 | 冻结的项目修订、画质、帧范围、工具版本与产物 | 1440p 正式输出 |

Visit 用稳定 ID 引用 Place；Clip 用稳定 ID 引用 Visit。数组位置与地点显示名称不承担身份标识。重访同一地点生成新的 Visit，旗子默认按 Place 保留一面，首次抵达后出现；重访不重复插杆。

真实时间保留精度：仅知道季度时保存 `2026 Q1`，不编造某一天。日后输入精确日期可更新 Visit，不强行改变影片剪辑节奏。EXIF 作为素材元信息保存，不能自动覆盖用户确认的行程。

## 项目输入与编排结果

项目文件保存意图和可编辑参数；渲染计划保存编译后的精确时刻、场景对象和依赖。两者分开版本化。

镜头段以时长表达：

```text
travel_start
  + travel_seconds → arrival
  + settle_seconds → photo_start
  + photo_seconds → photo_end
  + exit_seconds → photo_exit
  + gap_seconds → 下一个 travel_start
```

现有 V12 基准的天气从 `arrival - 0.35s` 开始，并随照片区间退场，保留作迁移对照。新的[天气编排器](weather-composer.md)由导演层在到站落旗后触发：2D 先导 → 3D 天气变化 → 持续天气，内容模块读取展示信号。天气的持续状态不再由单张照片的结束自动清空；六站宿主已接入，离站时由宿主统一退场。

项目示例的 `photo_asset_ids` 表示当前段选用的照片集合。v0.1 校验器与迁移基准限定每段一张；Visit 可以保存多张备选照片。多图播放时增加显式 PhotoClip 子轨，不能让多张照片隐式共用同一段起止时刻。

编译器一次性计算全局 cue 表、当前到访、已去地点集合、季节状态、相机状态和天气包络。随机效果使用固定 seed 与时间求值；从任意帧渲染应与顺序渲染一致，不能依赖上一次求值结果。

时间约定：输入秒数按十进制有理数解释；帧率保存为 `numerator/denominator`。计划统一使用从 0 开始的帧与半开区间 `[start, end)`，Blender 适配器才转换为从 1 开始的帧。事件在其时间之前的帧不可生效，调度边界使用 `ceil(time × fps)`；连续动画仍按每帧采样时间求值。44 秒、24 fps 对应 `[0, 1056)`。

## 模块边界

| 模块 | 负责 | 输入 → 输出 | 从现有实现提取 |
| --- | --- | --- | --- |
| domain | 地点、到访、素材、影片契约与引用校验 | Project → ValidatedProject | production-v12.json、travel-timeline.json |
| media | 素材导入、摘要、尺寸、代理图、来源 | 文件 → Asset / 本机映射 | research_album.py、个人照片来源记录 |
| director | 镜头段编排、语义事件、季节轨、影响范围 | Project → RenderPlan | create_production_v11.py 中的时间与相机逻辑 |
| geography | 坐标转换、高程、湖岸、地域网格、路线来源 | 地理数据 → 地表与路径数据 | prepare_production_v11.py、globe_cinematic.py |
| scene | 地球、地形 LOD、相机、路线与旗子 | RenderPlan / 地表数据 → Blender 场景 | create_production_v11.py、V11.2 片尾修正 |
| atmosphere | 共享季节、天气、风与灯光组合 | 季节状态 / WeatherCue → 场景参数 | weather_v12_common.py、create_production_v12.py |
| presentation | 独立的 photos、captions、timeline 子模块，共享布局与主题；地图标注与前景颗粒由适配器整合 | 帧状态 / 相机投影 / 素材 → 呈现计划 → RGBA 图层 | create_production_v12_overlay.py |
| pipeline | 作业状态、缓存、进度、恢复与产物注册 | RenderRequest → VerifiedArtifacts | render_production_v12.py、assemble_production_v11.py |
| review | 帧完整性、视频解码、图文与运动审阅素材 | 渲染结果 → ValidationReport | validate_production_v11_video.py、review_production_v12.py |

`domain` 和 `director` 使用普通 Python，不导入 `bpy`。Blender 适配器在独立进程里读取 RenderPlan。界面只操作应用服务，不直接修改 Blender 对象。

三维画面继续使用 Blender。天气已建立显式的本地效果注册、实例替换与渲染能力检查，允许效果片段组合和插拔；10 类具体三维与 2D 处理器已实现，运行命令和边界见[完整天气渲染](weather-rendering.md)。当前未实现第三方插件的自动发现、下载或安装。

### 照片、字幕与成片时间轴模块

`presentation` 已建立独立模块骨架，下分 `photos`、`captions` 和 `timeline`，由 `layout` 与 `themes` 共享布局、字体、配色和动画参数。三者与素材导入、镜头编排、三维场景解耦，具体职责及接口草案见[模块说明](../src/terra_cantata/presentation/README.md)。

时间轴按用户纠正改为密码锁式独立数字滚筒：年份四位与季度各自转动，未变化的数字保持静止，详见[滚轮模块](quarter-wheel.md)。V2 包含 Blender 图文适配器和 CPU 快速设计预览，已完成状态及关键画面验证。派生版本替换旧面板及照片下方字幕栏；照片模板和通用布局仍将单独设计。

`timeline` 专指成片中显示旅行年份、季度和地点的时间轴。它与编辑器的剪辑时间线使用相同事件来源，但承担不同职责。照片内容和字幕文本也与各自的展示样式分开，替换主题不修改旅行事实。

## 关键共享接口

```python
compile_project(project, assets, preset) -> RenderPlan
surface.sample(lon, lat, terrain_state) -> SurfaceSample
camera.evaluate(frame_time, shot_plan) -> CameraState
season.evaluate(frame_time, season_track) -> SeasonState
weather.evaluate(frame_time, clip_cues, wind) -> WeatherState
plan_invalidation(previous_plan, next_plan) -> DirtyRanges
build_blender_scene(plan, asset_bindings) -> SceneManifest
render(job_snapshot, completed_manifest) -> WorkerEvents
validate(artifacts, validation_policy) -> ValidationReport
```

这些是接口设计，不是当前已经可调用的实现。

`SurfaceSample` 同时提供实际海拔、显示位置与法线。路线、旗杆、湖岸、相机避障调用同一个采样器，使用相同的 LOD 和地域混合状态，避免路线穿山、旗子悬空或切换时跳动。

所有地理输入使用明确的经纬度字段和米制高度。球体半径、局部原点、显示夸张比例由地理模块转换，业务配置不暴露当前脚本里的任意 Blender 世界长度。

v0.1 地域契约使用不跨日期变更线的矩形边界；跨线地域需要先扩展范围模型和瓦片处理，不能静默套用阿尔卑斯示例。

所有图文布局使用参考画布、归一化锚点、安全区和图像原始宽高比。输出改为 1080p 或 4K 时重新布局并校验；不沿用写死的 2560×1440 像素位置。

场景生成器通过稳定 ID 注册对象与材质，例如 `place_id + role`。通过注册表取太阳、旗子和照片，不查找带 `V9 /`、`V11 /` 的显示名称。

## 季节、天气与照片联动

SeasonState 是一条全局状态：地球底图、地区地表、雪线、植被、水色与基础灯光读取同一个进度。四季以风格端点和混合权重表示；当前验收只覆盖冬→春，夏秋效果要新增参考帧后再验证。

WeatherState 是局部表现：云量、云尺度、雾、降水与局部光线。新核心把持续状态、效果实例、有向转换配方和渲染实现分开，接收明确的源／目标天气与触发时刻，直接按时间取值。多个状态按明确规则合成，不能逐帧乘到上一次灯光值上。

所有天气遵循[统一设计要求](weather-design.md)：场景内的 3D 天气、照片前后的空间表现和 2D 天气叠加共同形成远、中、近景层次。`world` 中的沙盘天气必须保留，不能由 `presentation` 的镜头前云幕替代；字幕、日期和静态地形本身不计作天气效果。各层共享 WeatherState，并在最终合成中检查实际可见性。

天气事实与表现分开保存：新天鹅堡的降雪依据为用户确认；其他站点的薄雾、晴天配色来自照片美术参考。照片上有积雪不等于拍摄时正在下雪。界面分别显示“天气依据”和“画面效果”。

联动通过共享状态传递：同一风场驱动旗布、云、三维雪及前景雪的投影；同一入退场包络驱动天气和画框边光。完整照片作为一个平面轻微推进，不自动制造建筑纵深。

## 渲染层与改动影响

逻辑模块和可独立合成的图层分别设计。

- `world`：地球、地形、水、三维旗子、路线、体积云、三维雪与真实阴影。
- `presentation`：照片、字幕、时间轴、地点标注、画框边光与前景颗粒。
- 合成：明确每层的色彩空间、alpha 类型和输出编码；保留当前三维 AgX、图文显示色彩的已验证观感。

三维云会投影、遮挡并影响光线，因此改变云不能只替换一个透明云层。确实可独立合成的前景颗粒可以单独缓存；进一步拆出图层要通过真实遮挡与色彩测试。

| 用户改动 | 默认需要更新 |
| --- | --- |
| 替换照片，布局不影响地图构图 | 该照片时段的 presentation、合成与校验 |
| 修改某张照片标题 | 该标题时段的 presentation、合成与校验 |
| 修改地点名称 | 该地点所有地图标注、照片标题、整条 HUD 中显示它的时段 |
| 减少前景雪花 | 对应 presentation 时段 |
| 缩小体积云、改变太阳或三维降雪 | 天气包络覆盖的 world 时段及联动的 presentation |
| 修改旗子造型 | 该旗出现到片尾的 world；尺寸影响布局时更新标注 |
| 修改相机 | 相应 world、投影标注及依赖构图的图文布局 |
| 调整镜头时长或地点顺序 | 重算后续 cue；不能只认被编辑的那一段 |
| 修改 DEM、湖岸或季节轨 | 相应空间/时间范围的 world，以及依赖地表的路线、旗子与相机 |

所有影响区间需要加上入退场、尾迹寿命、插值支撑区间。V1 对不明依赖保守扩大重渲范围。导出的 MP4 第一版重新合成完整文件；缓存的是昂贵的帧和场景数据，不承诺任意 MP4 拼接。

缓存键包含依赖内容摘要、编译器/模块版本、渲染器与设备环境、画质、色彩管理、seed、帧采样状态和资产摘要。`.blend` 文件哈希用于场景产物溯源；它不能独自判断哪些内容变化、哪些帧可复用。未证明等价时不跨场景复用帧。

## 应用与执行进程

```mermaid
flowchart TB
    UI[浏览器编辑器] --> API[本机 Python 应用服务]
    CLI[命令行入口] --> CORE[领域模型与镜头编排]
    API --> CORE
    API --> DB[SQLite 项目索引与任务状态]
    CORE --> PLAN[冻结的项目修订与 RenderPlan]
    PLAN --> QUEUE[持久化串行队列]
    QUEUE --> BW[独立 Blender worker]
    BW --> FRAMES[帧缓存与场景清单]
    FRAMES --> FF[FFmpeg 合成]
    FF --> QA[完整解码、画面检查]
    QA --> MP4[版本化成片]
    QUEUE --> EVENTS[有序进度事件]
    EVENTS --> UI
```

建议界面用 React + TypeScript，本机服务用 Python + FastAPI，作业状态用 SQLite，文件系统保存素材和产物。锁定具体依赖版本在进入实现阶段时完成。Python 与 TypeScript 共享项目 JSON Schema；类型由同一契约生成，避免两边维护不同定义。

耗时任务由独立 worker 执行，不能依靠 API 进程中的普通后台函数存活。FastAPI 官方对重计算也建议考虑进程外执行；本机版采用单 worker，不需要先引入分布式队列。[参考](https://fastapi.tiangolo.com/tutorial/background-tasks/#caveat)

Blender 通过参数数组启动后台脚本，设置 `--python-exit-code 1`。worker 输出结构化 JSONL 事件，日志单独保存。成功必须同时满足进程结果、完成事件、产物清单和后续校验；避免 Python 报错后进程退出码仍为 0 被当作成功。[Blender 命令行参考](https://docs.blender.org/manual/en/3.6/advanced/command_line/arguments.html)

不在本次设计中实现远程服务。首版本机服务绑定回环地址，只通过已登记素材 ID 访问项目文件；任务使用提交时的不可变快照，编辑中的新修订不会改动正在渲染的作品。

## 作业与恢复

主状态：`queued → preparing → building → rendering → encoding → validating → completed`。任何阶段可到 `failed`，错误必须带阶段、可重试原因和关联日志。

渲染阶段收到暂停请求后，完成当前帧并落盘再进入 `paused`；恢复是使用相同冻结输入的新执行尝试，读取已验证清单。编码或校验中的暂停先记录请求，在该子任务边界处理。取消进入 `cancelling → cancelled`，保留完整缓存；不要通过删除项目来停止任务。

worker 通过数据库事务领取任务并持有实例锁，默认 `max_blender_workers=1`。这表示一个 Blender 任务，不限制 Blender 内部 GPU/CPU 的正常并行。进程中断或心跳失联后任务进入 `interrupted`，确认旧进程已退出才能恢复，避免两个 worker 写同一缓存。

一帧先写临时文件，校验尺寸、解码、完整性与摘要后原子发布；缓存采用不可变文件。最终视频先写临时产物，只有完整解码、规格与黑帧检查通过后，才登记为已完成。

UI 展示阶段、完成帧数、复用帧数和基于近期实际速度的剩余时间范围。开场暗背景和有意转黑要在镜头策略中声明；黑帧检查按画面区域和镜头目的判断，不把 V12 的冬季亮图阈值硬套到所有项目。

## 界面与预览

左侧为到访/素材列表，中央为预览，右侧为地点、天气、照片与样式参数，底部为镜头时间线。左上角成片时间轴是影片中的设计元素，和编辑器底部时间线分别实现。

第一阶段即时预览负责地点顺序、照片构图和时间编排；优先使用地图/简化场景与已有渲染画面。Three.js 三维代理预览是后续可替换适配器，不重新实现一套完整 Cycles 材质。光影验收使用 Blender 单帧或短段代理渲染。

三档输出：构图草稿、短段效果预览、正式导出。画质参数和缓存分别标识；低清草稿不能混入正式帧。预览只渲染用户选择的片段，加上效果需要的边界帧；耗时不会被描述为即时。

## 计划中的代码目录

```text
apps/editor/                         # 浏览器编辑器，后续实现
src/terra_cantata/
  domain/                           # 模型、契约、引用和精度
  media/                            # 素材与来源
  geography/                        # 地理数据、地表、路径
  director/                         # 镜头计划与影响范围
  atmosphere/                       # 季节、天气与风状态
  presentation/                     # 滚轮与地名已实现，其他部分待扩展
    photos/                         # 照片展示、排布与切换
    captions/                       # 已实现中外文地名内容
    timeline/                       # 已实现季度滚轮、抵达状态、按帧求值
    layout.py                       # 共享布局与避让规则，待实现
    themes.py                       # 共享视觉主题，待共同设计
  adapters/blender/                 # 已实现滚轮图文；通用场景适配待提取
  adapters/ffmpeg/                  # 合成与视频检查
  pipeline/                         # 队列、缓存、恢复与事件
  api/                              # 本机应用接口
  cli/                              # 相同用例的命令行入口
contracts/                          # 已建立：输入契约
presets/                            # 已建立：视觉风格草案
examples/                           # 已建立：六站数据与基准时刻
tools/                              # 已建立：设计数据校验
```

接口草案：`create/update project`、`import assets`、`compile revision`、`estimate render`、`submit job`、`get job/events`、`pause/resume/cancel job`、`list/get artifacts`。HTTP 路由与命令行共同调用应用用例，不复制业务逻辑。预览视频端点支持 Range 请求，输出按版本保存。

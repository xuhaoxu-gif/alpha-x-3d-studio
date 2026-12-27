# Alpha-X 3D Studio

[![Version v0.2.0](https://img.shields.io/badge/Version-v0.2.0-2563eb)](package.json) [![Tests 58 cases](https://img.shields.io/badge/Tests-58%20cases-4d9615)](#开发与验证) [![License MIT](https://img.shields.io/badge/License-MIT-13935f)](LICENSE) [![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3278ad)](requirements.txt) [![Viewer Three.js](https://img.shields.io/badge/Viewer-Three.js-6e50ba)](web/app.js) [![Export STL | 3MF | STEP](https://img.shields.io/badge/Export-STL%20%7C%203MF%20%7C%20STEP-44546b)](#保存与导出)

**在你常用的 Agent 里说需求，在工作台里看模型、改零件、导出打印文件。** 你可以从一张手绘图、几张照片或一段环拍视频开始，也可以直接打开已有的 STL 或 3MF。工作台在本机运行，接入 AI 时沿用宿主的账号和模型。

Local 3D modelling from sketches, photos and orbit videos. Edit parts through a local MCP plugin for your existing agent.

[快速开始](#快速开始) · [AI 对话](#ai-多轮对话建模) · [看图选建模方式](#看图选建模方式) · [拆件与修改](#拆件与修改) · [保存与导出](#保存与导出) · [对比 Claude 3D Builds](#与-claude-3d-builds-对比) · [完整操作指南](docs/guide.md)

![工作台通过本机 Agent 插件连续两次修改四孔安装板，右侧能看到外径 36 毫米、孔径从 16 改到 20 毫米](docs/screens/chat-boss.jpg)

上图的四孔板厚 4 mm。第一轮加一个高出板面 12 mm 的圆形凸台，第二轮只扩大穿线孔。两轮完成后，整件仍为 100 × 64 × 16 mm。[下载可编辑的安装板设计](examples/mount-boss.json) · [安装本机 Agent 插件](docs/chat.md#安装插件)

## 快速开始

在 GitHub 的 Releases 下载并解压 `alpha-x-3d-studio-v0.2.0.zip`，或用 Git 克隆仓库。完整包已经包含插件。前端已打包，使用工作台无需安装 Node.js。建议使用 Python 3.11 或更高版本。macOS 首次可双击「安装并启动.command」，以后双击「启动工作台.command」。

也可以在项目根目录运行以下命令。

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -B studio.py serve
```

浏览器会打开仅监听 `127.0.0.1` 的本地工作台。保留终端，按 Control + C 停止。

**第一次试用**　点「设计」→「多角度照片建模」→「载入支架样例」→「重建并分件」。切换「装配预览」与「平铺打印」，看看两个零件怎样配合。内置样例用画布直接生成，和下方四视图示例的 JPEG 输入会有少量像素差异。

视频功能还需要 `ffmpeg` 和 `ffprobe`。使用 Homebrew 的 Mac 可以运行 `brew install ffmpeg`。手绘、照片和模板功能不需要 FFmpeg。Bambu Studio 联动仅适用于 macOS。

## AI 多轮对话建模

### 接入本机 Agent

工作台提供 [MCP 插件](plugin/)，可以接入 Codex、Claude Code 或其他支持本机 stdio MCP 的 Agent。**在 Agent 中选择或切换大模型，工作台无需另填 API Key。** 保留原对话就能接着提要求。更换宿主后，先让它读取当前模型，原对话不会随设计文件转移。

1. 按[安装说明](docs/chat.md#安装插件)启用插件。打开工作台，选「四孔安装板」→「AI 对话」→「连接本机 Agent」。
2. 回到原来的 Agent 对话，输入「用 Alpha-X 插件读取当前设计。在板中央加一个外径 36 mm、高出板面 12 mm 的凸台，中心开直径 16 mm 的通孔。」
3. 在工作台核对外形，再说「把通孔扩大到 20 mm，保留凸台外径和高度。」右侧会显示实际修改。点「撤销修改」可以回到上一步。

![四孔安装板初始状态，在 AI 对话里打开本机 Agent 连接](docs/screens/chat-connect.jpg)

### 只改选中的零件

打开「可拆销合页」，在「AI 对话」里点模型的左页，或者在「修改范围」里选第 1 件。连接后对 Agent 说「只把左页加宽 2 毫米」，再说「把这一件改名为左侧铰链」。左页从 33.9 mm 变成 35.9 mm，右页和插销保持原样。点「单件 STL」就能单独导出左页。锁定时，修改整机或其他零件的请求会被拒绝。

| 锁定左页后，右页和插销变为半透明 | 直接用本地指令改[四格收纳盘](examples/tray-handle.json) |
| --- | --- |
| ![选中单个合页零件，通过插件加宽并改名](docs/screens/chat-part.jpg) | ![逐轮修改收纳盘尺寸并增加左侧把手](docs/screens/chat-iterations.jpg) |

**不连接 Agent 也能改尺寸。** 在工作台输入「收纳盘，宽 180，壁厚 3，分成 4 格」，再输入「再加宽 10 毫米」「进深改为 100」「在左边加一个把手」。盘体宽 190 mm，加上把手后总宽为 212 mm。工作台输入框只识别本地规则，开放式要求请发给 Agent。

截图来自实际工作台。安装板和合页由测试脚本通过插件提交建模操作，展示的是工作台收到的需求摘要和几何结果。[查看操作范围、数据流和验证方法](docs/chat.md)

## 看图选建模方式

下面的截图都来自 Alpha-X 3D Studio。照片、线稿和视频采用仓库内的合成素材，方便你用相同输入复现。点图可以放大查看参数。在 GitHub 打开[示例 JSON](examples/) 后，点文件页的「Download raw file」下载，再点工作台右上角的「导入」继续编辑。

| 你手头有什么 | 从哪里开始 | 需要提供什么 |
| --- | --- | --- |
| 只有尺寸 | [参数模板](#参数模板) | 模板名称和关键尺寸 |
| 想直接画外形 | [手绘建模](#手绘建模) | 已知长度和厚度 |
| 纸上画好的零件 | [手绘线稿](#手绘线稿) | 闭合线稿、标定长度和厚度 |
| 一张俯拍照 | [单张照片](#单张照片) | 背景清楚的照片、比例和厚度 |
| 带侧孔或台阶的实物 | [四视图重建](#四视图重建) | 正面、背面、侧面、顶部和实测总宽 |
| 一段绕行视频 | [手机环拍](#手机环拍) | 完整一圈、绕行方向和实测总宽 |
| 已有 STL 或 3MF | [网格拆件](#网格拆件) | 带几何体、未经切片的模型文件 |

### 参数模板

选择收纳盘、四孔安装板、圆形垫圈或可拆销合页，拖动滑杆或直接输入数值。试着在底部输入 `收纳盘，宽 180，壁厚 3，分成 4 格`。工作台识别模板和参数，生成下图的四格收纳盘。合页模板还可以调节角度，检查左右页和插销的相对位置。

| [四格收纳盘](examples/tray.json) · 宽 180 mm | 可拆销合页 · 90° 装配预览 |
| --- | --- |
| ![收纳盘的宽度、壁厚和分格参数](docs/screens/tray.jpg) | ![合页的转轴和装配角度滑杆](docs/screens/hinge.jpg) |

### 手绘建模

点「手绘 / 照片建模」，用「手绘」画出外边界，再选「圆」和「画通孔」。用「标尺」点选上边的两个端点，填入 90 mm，厚度填 8 mm。核对蓝色实体和橙色通孔后，点「生成 3D 模型」。

| 画轮廓、开孔、标定两点间距 | [生成的转角板](examples/sketch.json) |
| --- | --- |
| ![画板上的手绘转角板，绿色标尺为 90 毫米](docs/screens/sketch.jpg) | ![转角板实体，左端有一个通孔](docs/screens/sketch-model.jpg) |

这里的 90 mm 是两个标记点的距离。手绘边缘略微外伸，所以成品外框总宽约 90.74 mm。要严格控制外框宽度，点「改用总宽」，按「实体总宽」标定。

### 手绘线稿

拍下纸上的草图，点「照片 / 线稿」，切换到「手绘线稿」。逐条核对识别结果，把尺寸线或多余笔迹设为「忽略」。同一张图里的实体可以分别填高度，圆孔可以改直径。

| [线稿输入](02-assets/轮廓识别测试/模拟线稿.png) · 识别出 6 条轮廓 | [生成模型](examples/drawing.json) · 1 个外框、5 个通孔 |
| --- | --- |
| ![手绘线稿模式下的外轮廓和五个孔](docs/screens/drawing.jpg) | ![线稿拉伸成的五孔安装板](docs/screens/drawing-model.jpg) |

### 单张照片

把零件平放在反差明显的背景上，镜头正对平面。选择「实物剪影」，检查外缘是否完整、孔内是否露出背景。示例把总宽设为 120 mm、厚度设为 6 mm，得到约 120 × 63.92 × 6 mm 的安装板。

| [模拟俯拍照片](02-assets/轮廓识别测试/模拟俯拍.jpg) · 核对外缘和孔位 | [照片建模结果](examples/photo.json) · 旋转检查厚度 |
| --- | --- |
| ![实物剪影模式下照片与轮廓叠加](docs/screens/photo.jpg) | ![单张照片重建的圆角板和五处通孔](docs/screens/photo-model.jpg) |

**一张照片无法量出厚度和盲孔深度。** 侧孔、凸台或背面外形要从其他方向补拍。上面两张图中，四角小孔的识别直径相差约 0.7 mm。[对照线稿和照片的识别结果](docs/guide.md#线稿和照片识别出的孔径为什么不同)

### 四视图重建

把实物保持在同一姿态，分别拍摄正面、背面、左侧或右侧、顶部。顶部照片下方朝向实物正面，背面由工作台自动镜像。逐张核对青色轮廓，输入实测尺寸，点「重建并分件」。

| [四个视图](02-assets/四视图测试/) · 正背面确定横孔，顶部确定底座孔 | [支架](examples/bracket.json) · 拆成两件后平铺 |
| --- | --- |
| ![正面、背面、右侧和顶部的识别结果](docs/screens/four-views.jpg) | ![支架底座和带横孔的立板分别落床](docs/screens/bracket-bed.jpg) |

[查看支架装配截图](docs/screens/bracket.jpg)。工作台只保留四个视图共同覆盖的空间。盲孔、隐藏内腔、螺纹和卡扣无法靠剪影确定，需另行测量。[四个方向怎么拍](docs/guide.md#怎样拍四张照片)

### 手机环拍

从正面出发，镜头与实物中部同高，保持距离和焦段，匀速绕行一圈。打开「视频环拍建模」，点「选择环拍视频」导入 MP4、MOV 或 M4V，也可点「试用合成样例」。

下图中，工作台从 8 秒的样例视频里分析了 96 个候选画面，选出 16 帧。取消勾选被遮挡的画面，核对角度和实测尺寸，点「重建并分件」。需要约束顶面或竖孔时，可以补一张顶视图。

| [关键帧](docs/keyframes.png) · 核对轮廓、秒数与方位 | [双层椭圆台](examples/orbit.json) · 装配预览 |
| --- | --- |
| ![环拍选帧窗口，每帧都能单独设置角度](docs/screens/orbit-frames.jpg) | ![从多个斜侧方向的轮廓重建的双层椭圆台](docs/screens/orbit-assembly.jpg) |

绕行速度不均时，可以标记经过两侧和背面的时间。**体积接近，局部尺寸也可能差几毫米。** 在[变速透视样例](examples/perspective.json)中，只校准时间时体积误差仅 0.23%，但 12 mm 的底座被估成了 16.80 mm。启用分层直壁校正后，底座约为 12.34 mm。这组数字只适用于该合成样例。[查看测量数据](examples/comparison.json) · [拍摄和校准方法](docs/guide.md#视频环拍建模)

## 拆件与修改

### 网格拆件

导入 STL 或含几何体的 3MF，点「拆解独立零件」。也可以直接点「拆解样例」，工作台会把合页分成左页、右页和插销。从列表选一件就能单独导出。这个入口按网格连接关系拆分，已经连成一体的外壳需要另行处理。

| 拆出三个独立外壳 | 单选左页，居中放到打印平面 |
| --- | --- |
| ![平铺的合页左右页和插销](docs/screens/split.jpg) | ![只显示选中的左页，保留原始轴孔](docs/screens/split-single.jpg) |

### 单独修改一个零件

四视图和环拍模型会尝试沿明显台阶拆分。台阶未必是真实接缝，可以取消自动切面，改用 X、Y、Z 手动切面。建议先确定分界，再改单件，重新切分会清空单件编辑。

导入[原始支架](examples/bracket.json)，选底座，把高度从约 11.90 mm 改为 15 mm，居中增加一个直径 6 mm 的通孔，点「应用修改」。立板尺寸不变，但底座以中心为基准增厚，顶面抬高了约 1.55 mm。将立板的装配偏移 Z 设为 1.55 mm，重叠提示消失。

| 底座增厚，并在中心开孔 | [调整后的支架](examples/bracket-edited.json) · 重新检查装配 |
| --- | --- |
| ![单件修改面板，底座高 15 毫米，孔径 6 毫米](docs/screens/base-edit.jpg) | ![加厚底座并抬高立板后的装配预览](docs/screens/adjusted.jpg) |

[查看重叠提示和修正步骤](docs/guide.md#加厚底座后怎样消除重叠提示)。装配偏移只调整预览位置。打印配合面仍需预留间隙，拆件不会自动生成连接结构。

## 保存与导出

| 「检查」里核对落床和试切片报告 | 「制作」里选择格式、查看零件清单 |
| --- | --- |
| ![双层椭圆台平铺试切，含 T65535 警告和未发送打印提示](docs/screens/slice.jpg) | ![3MF、STL、STEP 和可编辑设计导出面板](docs/screens/export.jpg) |

- **继续编辑**　点「保存版本」，工作台在 `projects/` 新建版本目录。也可单独下载设计 JSON，以后用「导入」打开。
- **只打印一件**　「AI 对话」中用「单件 STL」。在四视图、环拍或拆件面板中单独显示零件后，也可从「制作」导出 STL 或 3MF。STL 按毫米导入，3MF 只含几何体。交给其他 CAD 软件时可用分面 STEP，文件不带参数历史。
- **保留整套零件**　四视图或环拍模型可点「下载整件与分件包」。`original` 保留切分和修改前的整体，`part-01` 等是修改后的单件，另有 `parts.json` 和 `design.json`。
- **本机试切**　macOS 可调用 [Bambu Studio](BAMBU.md)。截图里的 P2S 预设报出 `T65535` 工具指令警告，需要复核结束代码。工作台不会下发打印任务。

## 与 Claude 3D Builds 对比

如果你已有常用的 Agent，想对着实物照片或视频逐件调整，再保存成本地文件，可以用 Alpha-X。需要在同一对话里查看剖面、演示运动或估算单件受力，可以参考 Claude 3D Builds。

| 任务 | Alpha-X 3D Studio v0.2.0 | Claude 3D Builds |
| --- | --- | --- |
| 多轮对话 | 在已有 Agent 会话里提要求。插件读取当前设计，逐轮修改模板、分层轮廓或实体特征 | 在 Claude 对话里描述用途、尺寸和约束，生成后继续提要求 |
| 模型选择 | 由宿主 Agent 选择模型，工作台无需额外密钥。支持本机 stdio MCP | 在 Claude 中使用。所列资料未说明接入第三方模型的流程 |
| 单件修改 | 点选或按编号锁定，改名、调尺寸、开孔、添加或切除实体。支持单件 STL | 可在 Parts 面板精确改值，用 Change 圈选区域，或用 Edit by hand 手动修改 |
| 撤销和版本 | 撤销、重做、保存本机版本和设计 JSON。切换选择或手动修改后会拒绝旧请求 | 可查看并恢复之前的设计版本 |
| 手绘和照片 | 在画板绘制、识别线稿或剪影，逐条指定实体、孔、尺寸和高度 | 可附照片或草图，手绘形状，圈选要修改的区域 |
| 四视图和环拍 | 逐张校对四个视图，也可从视频选帧、校准方位、补充顶视图 | 所列官方资料未说明专用四视图对齐或环拍视频自动选帧流程 |
| 零件与装配 | 按独立网格或台阶拆分，手动设切面，单件改尺寸、补孔、检查重叠 | 按零件改尺寸，可测距、剖切查看内部或用爆炸视图查看装配 |
| 运动与受力 | 合页角度演示和独立的矩形悬臂梁公式估算，不能模拟任意整机 | 可在物理场景中交互，并估算单件受力。应力测试不覆盖接头、倾倒和冲击 |
| 导入已有设计 | 设计 JSON、STL、几何 3MF。暂不导入 STEP | 可打开 STEP、STL、3MF、OBJ，对话还可附 DXF 或 SVG |
| 导出与制作 | STL、几何 3MF、分面 STEP、可编辑 JSON、独立零件包。macOS 可本机试切 | 提供制作和装配说明、STL、带颜色与打印设置的 3MF、STEP。扫描网格等不能导出为 STEP |
| 运行条件 | MIT 开源，工作台本机运行。插件需要同一台 macOS 或 Linux 电脑上的 Agent | Beta 面向 Pro、Max、Ultra，创建设计需要云端代码执行和文件创建能力 |

Alpha-X 一栏依据本仓库和工作台操作。Claude 资料核对日期为 2026 年 12 月 27 日。Claude 一栏依据 Anthropic 的[产品公告](https://claude.com/changelog/design-3d-parts-in-claude)、[操作与格式说明](https://support.claude.com/en/articles/19151300-get-started-with-claude-3d-builds)和[官方示例](https://claude.com/resources/articles/claude-3d-builds)。未实测 Claude，也未比较两款产品的精度或速度。官方资料未提及的功能仍待确认。

## 文件与隐私

工作台在本机处理图片、视频和模型。插件默认关闭。连接后，同一系统账户的程序可读取设计摘要并提交修改。Agent 可能将对话和工具结果发送给其云端模型，详见[对话数据范围](docs/chat.md#对话文件与隐私)。环拍视频使用临时文件，分析结束或失败后清理。照片和视频设计保留轮廓和参数，重新提取需要原素材。导入网格的 JSON 可能包含完整模型。分享前检查标注、文件名和本机检查报告。请勿将本地服务直接暴露到公网。

## 开发与验证

在已激活的 Python 虚拟环境中运行。首页的 Tests 徽章记录本版测试用例数，不代表持续集成状态。

```sh
python -B studio.py templates
python -B studio.py preview --input examples/orbit.json
python -B studio.py cad --input examples/frame.json
python -B -m unittest -q
python -B orbit_benchmark.py
```

`preview` 输出尺寸与网格检查。`cad` 在新目录保存设计、模型和制作说明。`python -B studio.py offline` 生成含四个默认模板的离线 HTML。

完整视频测试需要含 libx264 编码器的 FFmpeg，具备 libx265 时还会测试 HEVC。修改前端时，在项目根目录执行 `npm ci` 和 `npm run build`。[浏览器验收步骤](docs/guide.md#开发与验证)

安装浏览器测试依赖后，可运行 `python -B verify_chat_ui.py "$(mktemp -d)"`。脚本通过 stdio MCP 驱动真实工作台，检查连续修改、单件锁定、撤销、过期请求拦截、断开连接和导出回读。验收无需访问大模型。

## 许可与致谢

Harris · Alpha X Lab

项目原创代码和合成样例采用 [MIT 许可证](LICENSE)。前端包含 Three.js 和 OrbitControls，保留 [Three.js 作者的许可声明](web/THREE-LICENSE.txt)。Python 依赖、FFmpeg 和 Bambu Studio 独立安装，遵循各自的许可。

本项目独立实现，工作流程参考了 [Claude 3D Builds 发布说明](https://claude.com/changelog/design-3d-parts-in-claude)。

# Alpha-X 3D Studio

[![Version v0.3.0](https://img.shields.io/badge/Version-v0.3.0-2563eb)](package.json) [![Tests 74 cases](https://img.shields.io/badge/Tests-74%20cases-4d9615)](#开发与验证) [![License MIT](https://img.shields.io/badge/License-MIT-13935f)](LICENSE) [![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3278ad)](requirements.txt) [![Viewer Three.js](https://img.shields.io/badge/Viewer-Three.js-6e50ba)](web/app.js) [![Export STL | 3MF | STEP](https://img.shields.io/badge/Export-STL%20%7C%203MF%20%7C%20STEP-44546b)](#保存与导出)

**在 Codex 里说想做什么，在工作台看尺寸、拆开零件、导出打印文件。** 你也可以从手绘图、照片、环拍视频或现成的 STL、3MF 开始。工作台在本机运行，使用 Codex 时沿用已有登录。

[快速开始](#快速开始) · [茶叶罐实操](#用茶叶罐试一遍) · [手绘、照片和视频](#看图选建模方式) · [拆件与修改](#拆件与修改) · [保存与导出](#保存与导出) · [与 Claude 3D Builds 对比](#与-claude-3d-builds-对比)

![工作台中的茶叶罐已合盖，标注外径 92 mm、高 100 mm，右侧显示两轮真实的 Codex 修改记录](docs/screens/tea-talk.jpg)

**茶叶罐合上盖子有多高？** 画布标的是 **100 mm**，右侧对话里却写着 **97 mm**。前者是合盖后的高度，后者是罐身和旋盖并排放在打印板上的最大高度。切到「铺板」就能看到差别。

[茶叶罐设计 JSON](examples/tea-jar.json) · [生成螺纹、旋盖和试配环的脚本](examples/tea/tea_jar.py) · [对话与插件指南](docs/chat.md) · [建模与打印指南](docs/guide.md)

## 快速开始

在 GitHub Releases 下载并解压 **`alpha-x-3d-studio-v0.3.0.zip`**，或克隆仓库。完整包包含工作台、启动器、插件和茶叶罐。名称含 `-plugin-` 的轻量包只适合连接已运行的工作台。

在项目根目录打开终端，使用 Python 3.11 或更高版本。前端已打包，使用时无需 Node.js。

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

**在 Codex 中自动调用**　macOS 或 Linux 上，先安装并登录 Codex CLI，再运行一次以下命令。已有旧版插件的用户请先看[升级说明](docs/chat.md#安装插件)，避免注册两套同名工具。

```sh
codex mcp add alpha-x-studio -- "$PWD/.venv/bin/python" -B "$PWD/codex_studio.py" mcp
codex mcp get alpha-x-studio
```

在 Codex 中打开这个项目，新建对话，按宿主提示允许调用工具。说「打开茶叶罐样例，帮我看看盖好后有多高，先别改」。支持内置浏览器的桌面会话可在右侧显示预览。只有终端时，打开 Codex 返回的本机网址即可。预览页会自动连接，无需再点连接按钮，也无需给工作台配置 API Key。

**先看模型**　也可以直接运行 `python -B codex_studio.py launch --example tea-jar`，打开返回的网址。结束时执行 `python -B codex_studio.py stop`。只用本地几何功能可运行 `python -B studio.py serve --local-only`，点「打开与导入」选择 `examples/tea-jar.json`。用 Control + C 停止普通工作台。

macOS 也可双击「安装并启动.command」，之后双击「启动工作台.command」。普通启动会检测 Codex CLI，发送前请查看输入框下方的模式。视频建模需要 FFmpeg 与 ffprobe，使用 Homebrew 可运行 `brew install ffmpeg`。Bambu Studio 联动仅适用于 macOS。

## 用茶叶罐试一遍

这只罐子按「内径至少 7 厘米，高约 10 厘米，带盖，考虑密封」设计。螺纹和密封槽由[生成脚本](examples/tea/tea_jar.py)构造。下面用已有的两件式样例，演示怎样在工作台继续改设计。点任意截图可放大。

### Codex 自动调用

说出「打开茶叶罐样例」后，Codex 可根据[项目说明](AGENTS.md)调用 `studio_launch`。页面右侧出现绿色「Codex 已连接」，就可以接着问「罐口够不够 7 厘米」。当有多个预览时，用绿色状态旁的工作台编号指定要改哪一页。

![茶叶罐样例在本机预览中打开，右侧 Codex 已自动连接，修改范围是整个模型的两件](docs/screens/tea-start.jpg)

### 自然语言连续修改

保持「整个模型 · 2 件」，在右侧输入第一句。看到尺寸更新后，再发第二句。下面两轮都用已登录的 Codex CLI 实际执行。

| 你说的话 | 合盖后的尺寸 | 铺板占用 |
| --- | --- | --- |
| 想试试小一号的效果。把整套茶叶罐等比例缩放到原来的 98%，罐身和旋盖一起改。 | 外径 90.16，高 98 mm | 190.12 × 90.16 × 95.06 mm |
| 还是用原来的大小吧，恢复到 100%，保留这两个零件。 | 外径 92，高 100 mm | 194 × 92 × 97 mm |

![第一轮缩小至 98%，画布显示外径 90.16 毫米和高度 98 毫米，第二轮结果见页首](docs/screens/tea-scale.jpg)

页首是第二轮的结果。左右两处对话共用当前模型，各自保留聊天记录。要换模型，请在支持 MCP 的宿主中选择，再让它读取当前设计。[了解其他 Agent 与本地指令](docs/chat.md#其他本机-agent)

### 尺寸标注、组合与拆分

点「尺寸」开关标注。选「组合」看盖好后的外形，点「拆分」把两件拉开。再点罐身和「单看」，就能读到罐口**内径 72 mm**。外径 92 mm 包括壁厚和外侧纹理，不能用它判断能否放入直径 70 mm 的物品。

| 拆分看配合位置 | 单看罐身，检查开口 |
| --- | --- |
| ![罐身与旋盖沿装配轴分开，分别标出尺寸](docs/screens/tea-split.jpg) | ![罐身高 97 mm，外径 92 mm，开口内径 72 mm](docs/screens/tea-body.jpg) |

### 只改旋盖，再看打印布局

点旋盖，在「修改范围」确认选中第 2 件，再说「只把这件改名为『松绿旋盖』，尺寸不变」。修改后旋盖仍高 20.6 mm，罐身保持原样。只想重打盖子，选中它点「单件 STL」。需要整套时先点「铺板」，检查两件的位置，再从「导出」选择 3MF。

| 单看旋盖，检查螺纹 | 锁定第 2 件，单独改名 |
| --- | --- |
| ![旋盖独立显示，外径 92 毫米，高 20.6 毫米](docs/screens/tea-lid.jpg) | ![Codex 仅将选中的第 2 件改名为松绿旋盖，保留尺寸](docs/screens/tea-part.jpg) |

![罐身与旋盖分开铺板，打印占用宽 194、深 92、高 97 毫米](docs/screens/tea-bed.jpg)

「拆分」拉开已有零件，「铺板」显示实际导出布局。切换视图不会切开实体，也不会改写打印位置。导入其他模型时可[设置组合位置](docs/guide.md#组合位置和打印位置)，或[按独立网格拆件](#网格拆件)。

样例为内径 75 mm、线径 2.5 mm 的 O 形圈预留了密封槽。整体缩放也会改变螺纹和槽的尺寸。按原规格选圈时先恢复 100%，再用[短罐口试环](docs/guide.md#先试罐口和旋盖)检查配合。尚未实打或实测密封，装茶建议先用独立食品内袋。

### 找回保存的茶叶罐

点「保存版本」后，左上角选择框的「近期保存」会列出带时间的茶叶罐。也可以点「打开与导入」，直接选择存档，或把文件拖进窗口。「茶叶罐样例」保留原始尺寸，和你保存的版本分开显示。[找回旧版设计](docs/guide.md#重新打开保存的模型)

![近期保存里有刚保存的茶叶罐，下方另有内置样例与文件拖放区](docs/screens/tea-recent.jpg)

## 看图选建模方式

下面的截图都来自 Alpha-X 3D Studio。照片、线稿和视频采用仓库内的合成素材，方便你用相同输入复现。点图可以放大查看参数。在 GitHub 打开[示例 JSON](examples/) 后，点文件页的「Download raw file」下载，再拖入工作台继续编辑。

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

- **继续编辑**　点「保存版本」，工作台在 `projects/` 新建版本目录。也可单独下载设计 JSON，以后拖回工作台打开。
- **只打印一件**　在 Codex 或「AI 对话」面板中用「单件 STL」。在四视图、环拍或拆件面板中单独显示零件后，也可从「制作」导出 STL 或 3MF。STL 按毫米导入，3MF 只含几何体。交给其他 CAD 软件时可用分面 STEP，文件不带参数历史。
- **保留整套零件**　四视图或环拍模型可点「下载整件与分件包」。`original` 保留切分和修改前的整体，`part-01` 等是修改后的单件，另有 `parts.json` 和 `design.json`。
- **本机试切**　macOS 可调用 [Bambu Studio](BAMBU.md)。截图里的 P2S 预设报出 `T65535` 工具指令警告，需要复核结束代码。工作台不会下发打印任务。

## 与 Claude 3D Builds 对比

以茶叶罐为例，想看合盖后能否放进柜子、两件能否摆上打印板，可以在 Alpha-X 直接切换「组合」和「铺板」。想量模型上任意两点的距离，或剖开看内部结构，Claude 3D Builds 提供 Measure 和 Section。

| 任务 | Alpha-X 3D Studio v0.3.0 | Claude 3D Builds |
| --- | --- | --- |
| 从对话开始 | 注册完整包后，Codex 可按建模需求启动或复用本机工作台，预览自动连接。终端可返回本机网址 | 在 Claude 对话中描述用途、尺寸和约束，打开交互式 3D 设计 |
| 多轮与模型选择 | 可在 Codex 会话或工作台继续修改。页内使用已有 Codex CLI 登录，其他模型由 MCP 宿主选择 | 在 Claude 中继续追问和迭代。所列资料未说明接入第三方模型的流程 |
| 标注与测量 | 根据视图自动标出整机或单件外形尺寸，茶叶罐另标内径。未提供任意两点测距 | Measure 选取两点测距，Section 剖切查看内部 |
| 组合与拆分 | 组合、拆分、单看、铺板。可保存各件组合位置，保留独立的打印坐标 | Explode 拉开装配体查看零件关系，可结合剖面检查 |
| 只改一个零件 | 点选或按编号锁定，改名、调尺寸、开孔、添加或切除实体，可导出单件 STL | 在 Parts 面板精确改值，用 Change 圈选区域，或用 Edit by hand 手动调整 |
| 拆出可打印零件 | 按独立网格拆件，四视图和环拍模型可按台阶或手动切面分件。融合的普通网格需另行处理 | 可编辑已有零件。所列资料未说明从融合网格自动找出原始零件的流程 |
| 手绘与照片 | 在画板绘制、识别线稿或剪影，逐条设置实体、孔、比例和高度 | 可提供照片或草图，手绘形状并圈选修改区域 |
| 四视图和环拍 | 校准四个视图，或从视频自动选帧、校对方位、补顶视图 | 所列资料未说明专用四视图对齐或环拍视频自动选帧流程 |
| 版本与验证 | 撤销、重做、本机版本和设计 JSON。合页角度演示、矩形悬臂梁公式估算 | 版本恢复、物理交互、单件应力估算。应力测试不覆盖接头、倾倒和冲击 |
| 导入 | 设计 JSON、STL、含几何体的 3MF，暂不导入 STEP | STEP、STL、3MF、OBJ，对话还可附 DXF 或 SVG |
| 导出与制作 | STL、几何 3MF、分面 STEP、设计 JSON、分件包。macOS 可调用 Bambu Studio 试切 | STL、带颜色和打印设置的 3MF、无特征历史的 STEP。扫描网格等不能导为 STEP。Build it 提供制作流程 |
| 运行条件 | MIT 开源，工作台在本机运行。Agent 桥接需要同一台 macOS 或 Linux 电脑和同一系统账户 | Beta 面向 Pro、Max、Ultra，创建设计需开启云端代码执行和文件创建 |

Alpha-X 一栏依据本仓库与实际工作台。Claude 一栏于 2026 年 12 月 27 日核对 Anthropic 的[产品公告](https://claude.com/changelog/design-3d-parts-in-claude)、[功能及格式说明](https://support.claude.com/en/articles/19151300-get-started-with-claude-3d-builds)和[官方示例](https://claude.com/resources/articles/claude-3d-builds)。未实测 Claude，也未比较精度或速度。「资料未说明」仅指上述文档的覆盖范围。

## 文件与隐私

图片、视频和模型在本机处理。Codex 预览自动连接，普通浏览器里的外部 Agent 连接需手动开启。连接期间，同一系统账户下的程序可读取设计摘要并提交修改。发送页内对话时，Codex 会收到输入、近期对话和设计摘要，可能使用云端服务及账号额度。[对话数据范围与断开方式](docs/chat.md#对话文件与隐私)

环拍分析完成或失败后清理临时视频。照片和视频设计保留轮廓与参数，重新提取需要原素材。导入网格的设计 JSON 可能包含完整模型。分享前检查标注、文件名和本机检查报告。请勿把本地服务直接暴露到公网。

## 开发与验证

在已激活的 Python 虚拟环境中运行。首页的 Tests 徽章记录本版测试用例数，不代表持续集成状态。

```sh
python -B studio.py templates
python -B studio.py preview --input examples/tea-jar.json
python -B studio.py cad --input examples/frame.json
python -B -m unittest -q
python -B orbit_benchmark.py
```

`preview` 输出尺寸与网格检查。`cad` 在新目录保存设计、模型和制作说明。`python -B studio.py offline` 生成含四个默认模板的离线 HTML。

完整视频测试需要含 libx264 编码器的 FFmpeg，具备 libx265 时还会测试 HEVC。修改前端时，在项目根目录执行 `npm ci` 和 `npm run build`。[浏览器验收步骤](docs/guide.md#开发与验证)

安装浏览器测试依赖后，可运行 `python -B verify_chat_ui.py "$(mktemp -d)"`。脚本通过 stdio MCP 驱动真实工作台，检查连续修改、单件锁定、撤销、过期请求拦截、断开连接和导出回读。验收无需访问大模型。

运行 `python -B verify_library_ui.py` 可验证近期保存、拖放、错误提示和取消加载。运行 `python -B verify_views.py` 可检查茶叶罐尺寸、装配、单件导出和窄屏布局。[验证脚本及真实对话的区别](docs/chat.md#排查和复现)

## 许可与致谢

Harris · Alpha X Lab

项目原创代码和合成样例采用 [MIT 许可证](LICENSE)。前端包含 Three.js 和 OrbitControls，保留 [Three.js 作者的许可声明](web/THREE-LICENSE.txt)。Python 依赖、FFmpeg 和 Bambu Studio 独立安装，遵循各自的许可。

本项目独立实现，工作流程参考了 [Claude 3D Builds 发布说明](https://claude.com/changelog/design-3d-parts-in-claude)。

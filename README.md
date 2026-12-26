# Alpha-X 3D Studio

把手绘轮廓、实物照片或手机环拍视频做成可编辑的三维模型。你可以单独调整每个零件的尺寸、位置和孔位，再导出 STL、3MF 或分面 STEP。

A local 3D modelling workbench for sketches, photos and orbit videos. Edit individual parts and export printable meshes. Chinese UI, local processing, no API keys.

![双层椭圆台拆成底座与上层后的平铺预览](docs/parts.png)

## 快速开始

下载仓库 ZIP 并解压，或用 Git 克隆仓库。进入项目根目录。建议使用 Python 3.11 或更高版本。前端已打包，正常使用无需安装 Node.js。

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -B studio.py serve
```

macOS 也可以双击「安装并启动.command」。它在项目内创建虚拟环境并安装 Python 依赖。以后双击「启动工作台.command」即可。浏览器会打开本机地址。保留终端，按 Control + C 停止。

**环拍视频**需要另外安装 FFmpeg，确保终端能运行 `ffmpeg` 和 `ffprobe`。在已安装 Homebrew 的 Mac 上可运行 `brew install ffmpeg`。手绘和照片功能无需 FFmpeg。Bambu Studio 联动仅适用于 macOS，属于可选功能。

## 先试一个样例

1. 点「设计」→「视频环拍建模」→「试用合成样例」。程序会从 8 秒视频里选取 16 帧。核对青色轮廓，点「重建并分件」。
2. 切换「装配预览」和「平铺打印」，选中底座，修改高度，再点「应用修改」。选回「全部零件」，检查有没有装配重叠。
3. 点「下载整件与分件包」。压缩包里的 `original` 是分件前的整体，`part-01` 等文件是可独立切片的零件。导入 `design.json` 可继续编辑。

![合成环拍视频的选帧、角度校准和尺寸设置](docs/keyframes.png)

| 素材 | 工作台入口 | 适合的任务 |
| --- | --- | --- |
| 尺寸和参数 | 模型下拉框 | 收纳盘、垫圈、安装板、合页 |
| 手绘或线稿 | 手绘 / 照片建模 | 描边、标定比例、拉伸、开孔 |
| 正面、背面、侧面、顶部照片 | 多角度照片建模 | 用四个方向的轮廓约束外形 |
| 手机绕拍一圈的视频 | 视频环拍建模 | 选取 8 至 24 帧，补充斜侧面轮廓，可另加顶视图 |
| STL 或带几何体的 3MF | 导入 | 检查网格，拆分互不相连的闭合外壳 |

[拍摄、标定和拆件说明](docs/guide.md) · [可编辑样例](examples/) · [本机试切片说明](BAMBU.md)

## 精度与使用范围

拍摄时让物体静止，选择反差明显的纯色背景，平视绕行一圈。至少量出正面总宽，最好再量进深、高度和接合面的位置。

工作台将不同方向的轮廓沿视线延伸，取它们共同覆盖的空间。视频角度根据拍摄时间和轮廓变化估算。台阶只表示可能的分界。遮挡的内腔、螺纹、卡扣、真实接缝和打印公差需要实测。分面 STEP 不含原生参数化 CAD 特征树。

仓库提供两段合成视频和[逐组测量数据](examples/comparison.json)。即使总体积接近参考值，局部尺寸也可能偏差数毫米。打印前请核对尺寸、支撑、材料和装配间隙。工具只提供本机预览、模型导出和可选的试切片，不会向打印机发送任务。

## 文件与隐私

工作台仅监听 `127.0.0.1`。手绘、图片、视频和模型在本机处理。视频分析使用临时文件，完成或失败后清理。请勿把服务直接暴露到公网。

「保存版本」会在 `projects/` 下新建目录。照片与视频设计保存轮廓和参数，导入网格的设计文件可能包含完整原始模型。分享前检查标注、文件名和本机检查报告。只需分享打印件时，可单独提供 STL 或 3MF。

## 命令行与开发

以下命令在已激活的 Python 虚拟环境中运行。

```sh
python -B studio.py templates
python -B studio.py preview --input examples/orbit.json
python -B studio.py cad --input examples/frame.json
python -B studio.py serve --input examples/bracket.json
```

`preview` 输出尺寸与网格检查。`cad` 会在新目录写入设计、模型和制作说明。也可以运行 `python -B studio.py offline` 生成只含四个默认模型的离线 HTML。

```sh
python -B -m unittest -q
python -B orbit_benchmark.py
```

完整视频测试需要含 libx264 编码器的 FFmpeg，具备 libx265 时还会测试 HEVC。修改前端时使用 Node.js 和 npm，在项目根目录执行 `npm ci` 和 `npm run build`。浏览器验收步骤见[开发与验证](docs/guide.md#开发与验证)。

## 许可与致谢

Harris · Alpha X Lab

项目原创代码和合成样例采用 [MIT 许可证](LICENSE)。前端包含 Three.js 和 OrbitControls，保留 [Three.js 作者的许可声明](web/THREE-LICENSE.txt)。Python 依赖、FFmpeg 和 Bambu Studio 独立安装，遵循各自的许可。

本项目独立实现，工作流程参考了 [Claude 3D Builds 发布说明](https://claude.com/changelog/design-3d-parts-in-claude)。

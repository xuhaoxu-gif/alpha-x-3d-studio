# 用本机 Agent 连续修改模型

[返回项目首页](../README.md) · [草图、照片、视频与拆件](guide.md)

**在 Codex 里提需求，也可以直接在工作台的输入框里继续改。** 左侧宿主对话和右侧预览共用当前模型及选择范围。右侧调用本机已登录的 Codex CLI，它有自己的近期上下文，无法读取左侧的全部聊天记录。重要尺寸写入设计后，两边都能读到。

## 安装插件

在 macOS 或 Linux 上选择一种入口。工作台和宿主使用同一台电脑、同一个系统账户。在完整包根目录按[快速开始](../README.md#快速开始)创建 Python 虚拟环境、安装依赖。

### Codex 自动启动

安装、登录 Codex CLI 后，在完整包根目录执行一次以下命令。

```sh
codex mcp add alpha-x-studio -- "$PWD/.venv/bin/python" -B "$PWD/codex_studio.py" mcp
codex mcp get alpha-x-studio
```

从 v0.2.0 升级时，如果此前装过 marketplace 轻量插件，先在宿主中停用旧插件。若上次通过 MCP 命令注册，先用 `codex mcp get alpha-x-studio` 核对是否指向旧目录，确认后用 `codex mcp remove alpha-x-studio` 移除旧注册，再运行上面的命令。不同版本保存的设计留在各自的 `projects/`，可以把旧版的 `design.json` 拖进新工作台并保存新版本。

1. 在 Codex 中打开项目根目录，新建会话，让宿主读取 [AGENTS.md](../AGENTS.md)。保留宿主要求的工具授权步骤。
2. 说「打开茶叶罐样例，看看有多高」。Codex 可调用 `studio_launch`，样例参数为 `{"example":"tea-jar"}`。工具会启动或复用本机服务，返回预览网址。支持内置浏览器的桌面会话可在右侧打开，终端会话直接打开返回的网址。
3. 页面显示「Codex 已连接」后，先让它读设计。点「拆分」，选旋盖，再说「只把这件改名为松绿旋盖，尺寸不变」。检查右侧修改范围和画布尺寸。多页同时打开时用工作台编号指定目标。手动断开后，请在该页主动重连。
4. 结束时保存版本。在同一目录运行 `python -B codex_studio.py status` 查看服务，用 `python -B codex_studio.py stop` 停止。移除注册可执行 `codex mcp remove alpha-x-studio`。

![工作台只修改选中旋盖的名称，外径和高度保留原值](screens/tea-part.jpg)

[查看茶叶罐完整演示](../README.md#用茶叶罐试一遍) · [找回近期保存的模型](guide.md#重新打开保存的模型)

### 用轻量插件接入

轻量包提供 `studio_state` 和 `studio_apply`，不含工作台或 `studio_launch`。适合已有单独工作台的用户。使用完整包执行 `python -B studio.py serve` 后，再在插件包根目录选择一种加载方式。以下步骤与上面的自动启动方式任选其一。

支持 marketplace 的 Codex CLI 可以使用以下命令，安装后新开会话。请保留隐藏的 [marketplace.json](../.agents/plugins/marketplace.json) 及整个插件目录。

```sh
codex plugin marketplace add "$PWD"
codex plugin add alpha-x-3d-studio@alpha-x-lab
codex plugin list
```

### Claude Code

从解压目录运行以下命令，可在本次会话加载插件。先查看清单和代码，再按宿主提示确认目录信任和工具权限。

```sh
claude plugin validate "$PWD/plugin"
claude --plugin-dir "$PWD/plugin"
```

在 Claude Code 的 `/mcp` 中检查 `alpha-x-studio`。Claude Code 是插件宿主，此处没有调用 Claude 3D Builds。

### 其他本机 Agent

选择支持 stdio MCP 的宿主，按它的配置格式添加一个本地服务。命令用 `python3`，参数依次为 `-I`、`-B`、[studio_mcp.py](../plugin/studio_mcp.py) 的绝对路径。可在解压目录运行下面的命令得到路径。

```sh
python3 -c 'from pathlib import Path; print(Path("plugin/studio_mcp.py").resolve(strict=True))'
```

在宿主里选择可调用工具的模型。更换模型时先让它读取当前设计。插件不管理供应商、登录凭据或计费。只装工作台也可以使用模板、手绘、照片、环拍、导出和本地尺寸指令。

## 连接当前设计

以下步骤用于轻量插件和普通工作台。完整包的 Codex 面板会自动连接。

1. 选好设计，在「AI 对话」里点「连接本机 Agent」。界面显示「等待 Agent」和本页编号。
2. 在宿主对话里说「请用 Alpha-X 的 studio_state 读取当前模型，告诉我选中了哪一件，先别修改」。读取后工作台显示「已连接」。如果同时打开多个连接，把右上方的工作台编号告诉 Agent。
3. 提出修改要求，保留页面等待重建。对照右侧记录、三维预览和「检查」页。修改不合适可撤销。编辑完成后点「保存版本」或导出 JSON，再点「断开连接」。

![未连接时可用本地指令，右上角按钮开启本机 Agent 插件](screens/chat-connect.jpg)

## 两轮做出带穿线孔的凸台

在「四孔安装板」模板上使用默认尺寸，修改范围保留「整个模型」。下面两句话分别发给 Agent。

> 在板中央加一个外径 36 mm 的圆形凸台，高出板面 12 mm。在凸台中心开直径 16 mm 的竖直通孔，贯穿整块板。

> 把刚才的通孔扩大到 20 mm。保留凸台外径、高度和四角的安装孔。

![本机 Agent 提交两轮修改，工作台记录圆柱添加与切除的直径](screens/chat-boss.jpg)

板厚 4 mm，外框高度应为 16 mm。第二轮只改中心通孔，外框宽、深、高都不变。可下载[安装板设计](../examples/mount-boss.json)，导入后接着调整。这个示例用两个圆柱分别做并集和切除。生成复杂曲面、逆向恢复 CAD 特征树等要求超出当前插件的操作范围。

## 只改一件合页

切换模板后重新连接，在「AI 对话」里点左页。看到「已锁定第 1 件」后，说「只把这一件加宽 2 mm」，再说「改名为左侧铰链」。锁定期间，工作台不接受替换模板、改整机或修改右页和插销的操作。回到「整个模型」可解除锁定。

![高亮的左页已改为 35.9 毫米宽，右页和插销保留原样](screens/chat-part.jpg)

点「单件 STL」导出当前零件。验收样例的左页为 35.9 × 48 × 8.6 mm。单件文件会居中并落到打印平面上。只修改左页不会自动调整配合件，打印前还要复核间隙、孔位和装配运动。

## 直接输入本地指令

用 `python -B studio.py serve --local-only` 启动工作台，仅使用本地指令。输入「宽 180，壁厚 3，分成 4 格」，再依次输入「再加宽 10 毫米」「进深改为 100」「在左边加一个把手」。可下载[带把手的收纳盘](../examples/tray-handle.json)。这种模式使用有限的中文规则，不会代你把这段文字发到模型服务。

![收纳盘先加宽再加把手，带把手总宽为 212 毫米](screens/chat-iterations.jpg)

## 对话文件与隐私

- 普通工作台启动时检测 Codex CLI，找到后使用本机登录。可用 `--codex` 指定 Codex 或 `--local-only` 指定本地规则。页内发送时会把文字、最多 8 轮近期记录、模板和当前设计摘要交给独立的 Codex CLI 请求。需要可用的网络、登录和额度。工作台不要求另填密钥。
- Codex 预览自动连接，普通工作台需手动连接外部 Agent。连接后，同一系统账户下的本机程序可以读取设计摘要并提交建模操作。请只启用可信的插件和 Agent。主动断开时本页暂停连接。浏览器停止与工作台通信约 45 秒后，连接过期。
- `studio_state` 返回版本、模板参数、零件名称、尺寸、孔位、特征和受支持的操作。锁定单件时零件列表只含该件。自定义分层设计在查看整体时还会返回轮廓坐标。工作台不会通过这两个工具返回原始照片、视频、完整网格、标注或打印机配置。
- `studio_apply` 只接受版本、需求摘要和一项建模操作。它不能通过插件执行脚本、读写指定路径、调用切片器或下发打印。工作台检查目标、几何和版本，等待页面确认后才回复成功。宿主自身可能另有文件和终端权限。
- 宿主可能把对话和工具返回值交给云端模型。清空工作台记录不会删除宿主会话。设计 JSON 不保存插件会话或对话记录，但导入的网格、零件名称和手写标注可能已在设计中，分享前请检查。

## 排查和复现

| 遇到的情况 | 处理方法 |
| --- | --- |
| 一直显示「等待 Agent」 | 确认宿主已加载 `studio_state` 和 `studio_apply`，在 Agent 里明确要求读取当前设计。检查宿主的 Python 路径与目录信任。 |
| 提示版本过期、未确认或连接中断 | 让浏览器回到前台，检查已应用的修改，必要时重连并重新读取。避免重复加厚或开孔。 |
| 无法改整体 | 检查「修改范围」。在拆件面板单独显示某件时，先回到「设计」显示全部零件。 |
| 提示特征悬空或切断零件 | 核对毛坯尺寸、中心坐标和切除深度。修改尺寸后再次检查装配。 |

茶叶罐自动调用在 Codex CLI 中验证了从自然语言触发启动并返回网址。工作台截图由浏览器打开该网址后截取，缩放、恢复、锁定改名均使用已登录的 CLI。桌面能否自动显示右侧预览取决于当前会话的浏览器能力。

[verify_codex_preview.py](../verify_codex_preview.py) 默认只验证自动连接、状态同步和断开。运行 `python -B verify_codex_preview.py "$(mktemp -d)"` 即可。仅在明确要使用 Codex 额度时加 `--live`。

浏览器回归脚本 [verify_chat_ui.py](../verify_chat_ui.py) 用真实的 stdio MCP 插件和工作台验证安装板和合页。测试使用固定的建模操作，不对某个模型的语言理解能力打分。

# Alpha-X 3D Studio · Agent 插件

这个目录提供本机 stdio MCP 服务。要看到模型，还需要启动 Alpha-X 3D Studio v0.3.0 工作台。宿主需要可用的 Python 3.11+，与工作台在同一台 Mac 或 Linux 电脑、同一个系统账户下运行。插件只用 Python 标准库，模型和账号由宿主管理。

**需要 Codex 自动启动时，请下载完整包。** 轻量插件只提供读设计与提交修改两个工具。完整包在安装 Python 依赖后，从项目根目录执行以下命令注册启动器。打开项目并新建 Codex 会话，可直接说「打开茶叶罐样例」。请勿同时加载两套同名服务。

```sh
codex mcp add alpha-x-studio -- "$PWD/.venv/bin/python" -B "$PWD/codex_studio.py" mcp
codex mcp get alpha-x-studio
```

## 手动连接已有工作台

在解压后同时包含 `plugin/` 和 `.agents/` 的上级目录打开终端，选择一种方式。

**Codex**　使用支持插件的 CLI，添加本地目录，安装后新开会话。

```sh
codex plugin marketplace add "$PWD"
codex plugin add alpha-x-3d-studio@alpha-x-lab
codex plugin list
```

**Claude Code**　先检查插件，再为当前会话加载。请按宿主的目录信任与授权提示操作。

```sh
claude plugin validate "$PWD/plugin"
claude --plugin-dir "$PWD/plugin"
```

**其他宿主**　将以下命令对应的可执行文件和三个参数配置为本机 stdio MCP 服务，脚本使用实际绝对路径。

```sh
python3 -I -B "$PWD/plugin/studio_mcp.py"
```

## 第一次使用

在工作台打开「AI 对话」→「连接本机 Agent」。回到宿主对话，说「用 Alpha-X 的 studio_state 读取设计，先告诉我选中了哪一件」。在工作台选中合页左页后，可继续说「只把这一件加宽 2 mm」。

- `studio_state` 返回当前版本、选择范围、建模参数、零件摘要和操作格式。多页连接时需按工作台编号指定 `workspace`。
- `studio_apply` 接收 `revision`、简短需求 `intent` 和操作 `plan`。先读取再修改，每次一项操作。切换选择或撤销后请重新读取。遇到超时先核对页面，避免重复修改。

连接期间同一系统账户的本机程序可读取设计摘要并提交修改。宿主可能将对话和工具结果发给云端模型。只加载信任的插件，用完在工作台点「断开连接」。文件导出和切片在工作台手动完成。

Harris · Alpha X Lab · [MIT](LICENSE)

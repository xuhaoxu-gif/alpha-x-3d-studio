# Bambu Studio 本地联动

在项目根目录运行下列命令。把示例文件名换成自己的导出文件，带空格的路径保留引号。

```sh
python3 -B bambu.py status
python3 -B bambu.py check "模型.stl"
python3 -B bambu.py open "模型.3mf"
```

- **识别机型**　读取 macOS 正式版上次保存的系统机型，解析继承预设中的喷嘴直径和打印范围。预设无法证明正在连接的设备型号、装载耗材或实际喷嘴。识别不到时，在正式版中选好打印机并保存，或手动在切片软件中核对。应用安装在其他目录时，将环境变量 `BAMBU_STUDIO_APP` 指向 `.app` 完整路径。
- **试切片**　只接受毫米制 STL。使用已选机型自带的默认工艺和默认耗材，在临时目录运行桌面版命令行切片器。检查切片结果、层数和模型挤出轨迹，读取估算用时和耗材，退出后清除临时文件。不会复用自定义耗材或 AMS 槽位。切片结果含警告时需复核，不能据此判断零件强度、装配精度或打印安全。
- **打开模型**　仅请求 macOS 将 STL 或未切片的 3MF 交给 Bambu Studio。返回成功只表示已发出打开请求。遇到项目导入选项时，选择导入几何模型，使用本机配置。检查尺寸、朝向、支撑、喷嘴、耗材、盘面限制和分层预览。工具未集成发送打印、设备登录或远程控制。

## 切片警告

P2S 预设试切时，命令行版本可能报告 `Invalid T command (T65535)`。请在 Bambu Studio 内核对结束代码、支撑与分层预览。工作台不修改机型配置，也不保存或向设备发送 G-code。

参考 [Bambu Studio 官方命令行说明](https://github.com/bambulab/BambuStudio/wiki/Command-Line-Usage) 和 [官方安装包](https://github.com/bambulab/BambuStudio/releases)。

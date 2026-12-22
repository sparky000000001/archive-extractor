# 解压工具

一个面向 Windows 的本地解压小工具：界面简洁、无广告、无联网行为，双击即可把常见压缩包解压到指定目录。

![界面预览](preview.png)

## 功能

- 图形界面选择压缩包和输出目录
- 支持把压缩包或文件夹直接拖入窗口
- 支持查看压缩包内容、显示文件大小和加密状态
- 支持加密 ZIP / 7Z / RAR 的密码输入
- 默认在目标目录下创建“压缩包同名子文件夹”，避免文件散落
- 可选择是否覆盖已有文件、完成后是否自动打开输出目录
- 后台线程解压，界面不卡死，可随时取消
- 自动阻止 `../` 目录穿越和绝对路径，跳过符号链接/特殊文件
- 支持命令行调用，方便脚本批量使用
- 单文件 EXE，无需安装 Python 即可运行

## 支持格式

| 格式 | 说明 |
| --- | --- |
| ZIP / JAR / APK / EPUB | 内置支持，可输入密码 |
| TAR / TAR.GZ / TGZ / TAR.BZ2 / TAR.XZ | 内置支持 |
| GZ / BZ2 / XZ | 内置支持单文件解压 |
| 7Z | 自动调用本机 7-Zip |
| RAR | 自动调用本机 7-Zip 或 WinRAR / UnRAR |

> 7Z、RAR 的解码算法不在 Python 标准库中。程序会自动查找本机安装的 7-Zip、NanaZip、WinRAR 或 UnRAR；未安装时会给出明确提示。安装 7-Zip 后重新打开本程序即可。

## 直接使用

1. 双击 `dist\解压工具.exe`（仓库不带 EXE，先按「构建 EXE」生成，或直接用 `启动解压工具.bat` 跑源码）。
2. 选择压缩包，或直接把压缩包拖进窗口，确认解压目录。
3. 需要时填写密码，点击“开始解压”。

也可以把压缩包拖到 `dist\解压工具.exe` 图标上，或直接拖进程序窗口，程序会自动载入该文件。

如果还没有生成 EXE，可以双击 `启动解压工具.bat`，用本机 Python 运行。

## 从源码运行

要求 Python 3.10+，Tkinter 随 Python 自带。

```powershell
cd archive-extractor
python archive_extractor.pyw
```

## 构建 EXE

需要 Python 3.12+ 和 PyInstaller：

```powershell
cd archive-extractor
python -m pip install pyinstaller
python build_exe.py
```

生成结果：

```text
dist\解压工具.exe
```

也可以双击 `构建EXE.bat`。

## 命令行用法

```powershell
python extractor_core.py "资料.zip" -o "解压结果"
python extractor_core.py "加密.zip" -o "解压结果" -p "密码"
python extractor_core.py "旧文件.zip" --no-overwrite
```

不指定 `-o` 时，会在压缩包旁边创建同名文件夹。

## 测试

```powershell
cd archive-extractor
python -m unittest discover -s tests -v
```

测试覆盖 ZIP/TAR.GZ/GZ 解压、覆盖策略、内容列表、路径穿越拦截，以及 Windows 原生拖放消息处理等。

## 目录结构

```text
解压工具/
├─ archive_extractor.pyw   图形界面入口
├─ extractor_core.py       解压核心逻辑 + 命令行入口
├─ windows_drop.py         Windows 原生文件拖放支持
├─ build_exe.py            PyInstaller 构建脚本
├─ version_info.txt        EXE 文件属性
├─ icon.ico                程序图标
├─ 启动解压工具.bat        优先运行 dist 里的 EXE
├─ 构建EXE.bat             构建入口
├─ tests/                  自动化测试与 UI 截图工具
└─ tools/                  图标生成脚本
```

## 安全说明

- ZIP/TAR 内置解压会先把包内路径映射到输出目录，拒绝 `..`、绝对路径和盘符路径；7Z/RAR 由本机 7-Zip 或 WinRAR 处理，建议使用最新版后端。
- 默认跳过 ZIP/TAR 中的符号链接、硬链接和特殊设备文件。
- 解压过程先写 `.part` 临时文件，成功后再替换目标文件，避免中断后留下半截文件。
- 程序不联网、不上传文件，所有处理都在本机完成。
## 许可

本项目采用带实体限制的自定义许可：**禁止 Anthropic 及其关联方以任何方式使用**，详见 [LICENSE](LICENSE)。该许可属于 source-available，非 OSI 标准开源许可。

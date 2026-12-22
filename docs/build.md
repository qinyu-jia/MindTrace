# 增强引擎重建

当前机器在项目内保留 ViZDoom 1.3.3 源码与可执行文件。增强引擎的 Python 协议保持原样，Python 使用 1.3.3 上游包。事件由房主写入本局的临时文件，再由 Python 转成观战与个人档案。没有全局安装或发布。Windows 网页通过 WSL 启动独立对局进程。

- 源码归档位于 engine/src_good.tgz，原始项目为 [ViZDoom 1.3.3](https://github.com/Farama-Foundation/ViZDoom/tree/1.3.3)。保留上游源码注释与各组成部分的许可。
- 补丁位于 [engine/mindtrace-events.patch](../engine/mindtrace-events.patch)。在伤害、范围伤害、武器开火与死亡流程记录事件。伤害事件保留直接致伤物、攻击者与受击者的区别。
- 编译依赖 CMake、C++11 编译器、Boost、SDL2、JPEG、BZip2、Zlib 等。当前 WSL 使用项目内提取的 SDL2 和运行库，库与包信息位于 engine/deps/。
- Python 3.12 WSL 环境为 engine/.linux。依赖见 requirements.txt。增强二进制由 engine/bin/ 提供，该目录中的 vizdoom.pk3 与 1.3.3 Python 包配套。

从当前 Windows 项目根目录执行：

~~~powershell
wsl.exe -d IKTV-EM -- bash tools/build-engine.sh
wsl.exe -d IKTV-EM -- engine/.linux/bin/python -m tools.rocket_probe
~~~

如果换机器，可先在对应的 Linux 环境准备同一套构建依赖与独立 Python 环境，再生成增强引擎。Windows 的自动交接目前使用本机已有的 IKTV-EM 发行版名称。也可直接在 Linux 用项目环境启动服务，或在 Windows 上单独运行标准引擎。

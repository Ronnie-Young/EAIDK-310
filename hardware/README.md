# EAIDK-310 板卡资料

实物包装为 OPEN AI LAB EAIDK-310-P0，主板丝印 EAIDK310 V1.0。原理图标注的设计版本和板上丝印需要分别记录。有不同批次时先核对接口、内存、无线模组和原理图。

| 硬件 | 说明 |
| --- | --- |
| 处理器 | Rockchip RK3228H，4 核 Cortex-A53，ARM64。Linux 与 U-Boot 使用 RK3328 平台代码 |
| 内存和存储 | 1 GB LPDDR3、8 GB eMMC，背面 microSD 卡槽 |
| 网络 | 10/100 Mb/s 有线以太网，AP6255 双频 Wi-Fi 和蓝牙。当前社区构建优先使用有线网络 |
| 显示与音频 | HDMI，3.5 mm 音频口 |
| USB 和供电 | 3 个 USB 2.0、1 个 USB 3.0，Micro-USB 5 V 输入 |
| 扩展接口 | 40 针 CON1，GPIO、I²C、SPI、UART。按本板原理图核对引脚功能和电压 |
| 板上按键 | RESET 复位、RECOVER 恢复、MASKROM 改变启动路径 |

## 原厂文档

| 本仓库文件 | 定位 |
| --- | --- |
| [主板原理图](../output/pdf/EAIDK-310原理图.pdf) | 第 3 页框图，第 16–17 页存储，第 21–22 页无线及连接器 |
| [C 语言公开教程 V0.1.1](../output/pdf/EAIDK-310公开教程C语言版_V0.1.1_20200113.pdf) | 第 19–22 页原厂烧写，第 24 页 GPIO |
| [Python 公开教程 V0.1.0](../output/pdf/EAIDK-310公开教程Python版_V0.1.0_20200305.pdf) | 第 6–8 页布局与串口，第 13–14 页扩展接口，第 15–18 页登录与网络 |
| [系统资料索引](../EAIDK-310资料索引.md) | 原厂 Ubuntu、Fedora 28、Android 及社区镜像来源 |
| [文档 SHA-256](../output/pdf/SHA256SUMS) | 在 PDF 目录内核对归档文件 |

原厂 4.4.167 源码的板级文件在[硬件记录](device-ref/rk3328/eaidk-310/hardware-reference.md)中记为 `rk3228h-eaidk.dtsi` 和 `rk3228h-eaidk-linux.dts`。可据此核对卖家提供的包。公开备份中的 `kernel` 目录内容未经核实，完整原厂 BSP 尚未确认。原厂分区镜像只适用于对应恢复流程。

## 串口与调试

使用支持 **1500000 波特、3.3 V TTL** 的 USB 串口适配器。UART2 控制台为 8N1，无流控。先看丝印和原理图确认 CON2 的 1 号脚，再按下表连接。板子独立使用 Micro-USB 供电。

| CON2 | 板端 | 适配器端 |
| --- | --- | --- |
| 1 | 3.3 V | 留空 |
| 2 | RX | TX |
| 3 | TX | RX |
| 4 | GND | GND |

- [本仓库镜像启动步骤](../docs/first-boot.md)和[社区上板记录](device-ref/rk3328/eaidk-310/hardware-reference.md)说明了 eMMC 与 TF 卡的引导顺序。
- [硬件注意事项](device-ref/rk3328/eaidk-310/corrections-and-gotchas.md)记录了 SD 电压、供电和管脚差异。
- [主线适配情况](device-ref/rk3328/eaidk-310/mainline-enablement-status.md)及 [boot2deb 原始说明](boot2deb-board.md)记录了上游测试范围。原始说明针对其 Debian Forky，内含会擦除设备的命令，操作前请核对目标。

## 内核和引导

| 目的 | 参考文件 |
| --- | --- |
| Linux 设备树和驱动选择 | [板级 DTS](linux/rk3328-eaidk-310.dts) · [SoC 内核配置片段](linux/rk3328.config) · [内核方案](linux/rk3328-mainline.toml) |
| 引导器目标 | [defconfig](u-boot/configs/eaidk-310-rk3328_defconfig) · [U-Boot DTS](u-boot/arch/arm/dts/rk3328-eaidk-310.dts) · [DDR 配置](u-boot/arch/arm/dts/rk3328-eaidk-310-u-boot.dtsi) |
| 两份适配补丁 | [内核补丁](patches/rk3328/kernel/) · [引导器补丁](patches/rk3328/uboot/boards/eaidk-310/) |
| 版本与上游 | [板级默认值](linux/eaidk-310.toml) · [构建来源](../ci/upstream.env) · [第三方许可](../THIRD_PARTY.md) |

Linux 和 U-Boot 各有自己的设备树。此目录提供可阅读的源码和配置副本。云端构建从固定提交取源码并比对 DTS、SoC 配置和补丁。没有提交预编译的 DTB，也没有收录设备序列号、卖家照片或个人账号凭据。

比对后，构建器应用[本项目的 Linux 板级补丁](linux/eaidk-310-board.patch)。TF 卡曾在 50 MHz 下出现连续数据超时，当前将 `ff500000.mmc` 限制为 4 位、最高 25 MHz，理论带宽上限为 12.5 MB/s。实板稳定性仍待验证。eMMC、无线 SDIO、供电配置和 U-Boot 维持原设置。板载网口显式沿用 Linux 7.4 驱动的 TX、RX 默认值。每份镜像都会校验启动菜单实际引用的 Linux DTB。

# EAIDK-310-P0 系统与硬件资料

核对日期为 2026-12-30。包装型号末尾是 P0，主板丝印为 EAIDK310 V1.0。OPEN AI LAB 的教程第 6–8 页所示布局和规格与照片相符。照片只能确认板型，无法确定这块板当前的 eMMC 内容。

**原厂发布过 Ubuntu、Fedora 28 和 Android。** 想复现原厂环境可取下方备份。想在保留出厂系统的情况下试用 Linux，建议先试适配本板的 Debian 12 启动卡。1 GB 内存更适合命令行和轻量服务。

## 原厂镜像去哪里找

[百度网盘公开备份](https://pan.baidu.com/s/1b0JwzrvuC1TcEB_0s3nW5A?pwd=1uyk)，提取码 `1uyk`。进入 **EAIDK-310 → EAIDK-310_IMAGE**。这是[开发者转存的卖家资料](https://blog.csdn.net/Elko_265/article/details/131316611)。已查看分享目录，未下载整包，无法核验原厂签名或文件内容。

| 目录中可见的名称 | 网盘显示 | 说明 |
| --- | --- | --- |
| `EAIDK-310 Images-Ubuntu.rar` | 698.3M | 社区资料记为 Ubuntu 16.04 桌面版，Linux 4.4 |
| `EAIDK-310 Images-Android.7z` | 378.5M | 社区资料记为 Android 8.1 |
| `固件烧录工具与驱动` | 3 项 | 烧录工具和电脑端驱动所在目录 |
| `EAIDK-310_V1.2.0`、`EAIDK-310_V1.1.5.zip`、`EAIDK310_V1.1.4.zip` | 文件夹及两个压缩包 | 文件名未注明发行版，不能据此确定哪个是 Fedora 恢复包 |

- [历史烧录教程及官网截图](https://developer.cloud.tencent.com/article/1813521)显示，2019-08-13 的 EAIDK-310 下载列表同时有 Ubuntu、Android、Fedora 28。教程展示的 Ubuntu 解压目录为 `ubuntu/v1.0_20190618`。该编号是固件版本，Ubuntu 发行版版本号来自上面的社区记录。
- 原厂公开教程第 19 页写明预装 Fedora 28 + LXDE。第 19–22 页介绍 Windows 和 Linux 下的烧写方式，包括双系统选项。原厂 Linux 包按分区烧写，配套工具用 `config_linux`。向卖家确认备份内容时，可核对 `MiniLoaderAll.bin`、`parameter-linux.txt`、`uboot.img`、`trust.img`、`boot_linux.img` 和 `rootfs.img` 是否齐全。覆盖 eMMC 前先备份。
- 本次访问 `www.eaidk.com` 和 `ftp.eaidk.net` 均未能解析。[Canonical 当前支持的开发板列表](https://ubuntu.com/hardware/docs/boards/how-to/ubuntu_supported/)中未见 EAIDK-310，也未查到板厂提供的 Ubuntu 22.04 或 24.04 整板镜像。[Ubuntu 16.04 和 18.04 已结束标准支持](https://ubuntu.com/security/esm)，[Fedora 28 已停止维护](https://fedoraproject.org/wiki/Releases/30/HouseKeeping)。这些旧版本适合离线实验和恢复原厂环境。

## 社区系统

| 选择 | 获取方式与适用范围 |
| --- | --- |
| **Debian 12 启动卡** | [发布说明](https://github.com/theboleslaw/eaidk-310-deb/releases/tag/v1.0.0) · [镜像 .img.xz](https://github.com/theboleslaw/eaidk-310-deb/releases/download/v1.0.0/eaidk-310-debian-bookworm.img.xz) · [校验文件](https://github.com/theboleslaw/eaidk-310-deb/releases/download/v1.0.0/SHA256SUMS)。作者报告 Linux 6.8.4、有线网络、Wi-Fi、HDMI、USB 键盘和 SSH 可用，未确认蓝牙。 |
| **Ubuntu 22.04 ARM64** | [移植记录](https://github.com/EiveLL/EAIDK-310)。保留原厂引导和 Linux 4.4 内核，替换根文件系统。Wi-Fi 和蓝牙还依赖原厂 `/system` 中的文件。需要自己制作镜像。 |
| **Armbian 5.91 桌面版** | [社区存档](https://files.kos.org.cn/rockchip/eaidk310/) · [镜像 .7z](https://files.kos.org.cn/rockchip/eaidk310/Armbian_5.91_Eaidk-310_Ubuntu_bionic_default_4.4.184_desktop.img.7z)。Ubuntu 18.04 Bionic，内核 4.4.184。适合旧软件兼容性实验。 |
| **Debian 13 和较新内核** | [社区移植项目](https://github.com/ljj13/EAIDK-310)记录了 Debian 13 实机环境。[发布页](https://github.com/ljj13/EAIDK-310/releases/tag/v2026.12.28)提供 Linux 6.18.71 内核包，不能直接当整盘镜像写卡。 |

Debian 12 和 Armbian 两个下载地址均已抽查文件头，分别返回 XZ 和 7-Zip 数据。未下载完整镜像或在实板上启动。原理图和部分固件名中会出现 RK3328。请优先选标明 EAIDK-310 的镜像，[已有用户反馈](https://forum.armbian.com/topic/28793-how-to-build-armbian-for-rk3228h-with-existing-img-files-from-manufacturer/)其他 RK3328 板的镜像能启动但网络和蓝牙异常。

### 保留 eMMC 试用 Debian 12

1. 先不插卡，接 HDMI、键盘和稳定的 5 V / 2 A Micro-USB 电源。若能进 Linux，运行 `cat /etc/os-release`、`uname -a` 和 `lsblk` 记录现状。
2. 下载上表中 Debian 12 v1.0.0 的镜像。在 macOS 的下载目录运行 `shasum -a 256 eaidk-310-debian-bookworm.img.xz`，与发布者列出的值对照。该值与 GitHub 发布附件的摘要一致。

   ```text
   9a13e79eb85c95917b7b6db50c776ef9139f43f64ec09775e49871749c5f2afb
   ```

3. 按[作者说明](https://github.com/theboleslaw/eaidk-310-deb)用 balenaEtcher 把 `.img.xz` 写入空闲的 8 GB 或更大 microSD 卡。**写卡会清空目标卡**，确认选对设备。断电后插卡开机。作者说明该镜像从卡启动，正常关机、断电并拔卡可回到板载系统。
4. 该镜像默认控制台自动登录 root，SSH 使用公开的初始口令。首次启动建议先断网，用键盘修改 root 和 eaidk 的密码，再接入可信网络。它使用定制内核，升级内核或 U-Boot 前要确认板级兼容性。

## 本地资料索引

资料来自[第三方镜像站](https://files.kos.org.cn/rockchip/eaidk310/)，保留 PDF 原文。两版公开教程均由 OPEN AI LAB 编写。

| 本地文件 | 常用页码 | 在线来源 |
| --- | --- | --- |
| [Python 版公开教程](output/pdf/EAIDK-310公开教程Python版_V0.1.0_20200305.pdf) | 第 6–8 页为正反面、规格和串口，第 13–14 页为扩展接口，第 15–18 页为首次登录和网络 | [PDF](https://files.kos.org.cn/rockchip/eaidk310/EIADK-310%E5%85%AC%E5%BC%80%E6%95%99%E7%A8%8B/EAIDK-310%E5%85%AC%E5%BC%80%E6%95%99%E7%A8%8BPython_V0.1.0/EAIDK-310%E5%85%AC%E5%BC%80%E6%95%99%E7%A8%8BPython%E7%89%88_V0.1.0_20200305.pdf) |
| [C 语言版公开教程](output/pdf/EAIDK-310公开教程C语言版_V0.1.1_20200113.pdf) | 第 19–22 页为系统和烧录说明，GPIO 分布见第 24 页 | [PDF](https://files.kos.org.cn/rockchip/eaidk310/EIADK-310%E5%85%AC%E5%BC%80%E6%95%99%E7%A8%8B/EAIDK-310%E5%85%AC%E5%BC%80%E6%95%99%E7%A8%8BC_V0.1.1/EAIDK-310%E5%85%AC%E5%BC%80%E6%95%99%E7%A8%8BC%E8%AF%AD%E8%A8%80%E7%89%88_V0.1.1_20200113.pdf) |
| [EAIDK-310 主板原理图](output/pdf/EAIDK-310原理图.pdf) | 第 3 页为框图，第 16–17 页为 TF 卡和 eMMC，第 21–22 页为无线模组和连接器 | [PDF](https://files.kos.org.cn/rockchip/eaidk310/EAIDK-310%E5%8E%9F%E7%90%86%E5%9B%BE.pdf) |

硬件为 Rockchip RK3228H，四核 64 位 Cortex-A53，最高 1.3 GHz，Mali-450 MP2，1 GB LPDDR3 和 8 GB eMMC。带百兆网口、双频 Wi-Fi、蓝牙、1 个 USB 3.0 和 3 个 USB 2.0、HDMI、3.5 mm 音频和 40 针扩展接口。调试串口是 UART2，波特率为 1500000。

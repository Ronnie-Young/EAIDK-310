# OPEN AI LAB EAIDK-310 · ARM64

为 **EAIDK-310-P0 / RK3228H** 构建可写入 microSD 卡的 Linux 镜像。一次手动操作，在同一个 GitHub Actions Run 中并行生成四份镜像。Ubuntu 和 Debian 各自维护发行版目录和版本锁，共用板级配置。

**实验性适配。** 四份镜像均待实板验证。准备一张空闲的 TF 卡，先保留 eMMC。上游在相近配置上验证过以太网、HDMI 和 USB 输入。AP6255 的固件和板级校准文件尚未配齐，请勿依赖 Wi-Fi、蓝牙、音频或 USB 3.0 满速。

| 系统与配置 | Lite 纯命令行 | Desktop 图形界面 | 本地用户 |
| --- | --- | --- | --- |
| [Ubuntu 26.04 LTS · Resolute](ubuntu/26.04/) | Ubuntu Lite | Ubuntu Xfce | `ubuntu` |
| [Debian 13 stable · Trixie](debian/13/) | Debian Lite | Debian Xfce | `debian` |

四版默认英文、UTC、有线 DHCP 和 SSH。首次在串口或本地键盘上设密码。参考 [Raspberry Pi OS 的版本划分](https://www.raspberrypi.com/software/operating-systems/)，按用途分为两类。

- [Lite](profiles/lite/) 只带命令行和基本工具，适用 1 GB 内存的开发板、SSH 和后台服务。
- [Desktop](profiles/desktop/) 采用 Xfce + X11 和 LightDM，带 Xfce Terminal、Thunar、Mousepad 和 GNOME Web（Epiphany）。不配置自动登录，不预装办公套件。板上内存有限，建议少开浏览器标签。

[下载已发布镜像](https://github.com/Ronnie-Young/EAIDK-310/releases) · [启动、登录与排查](docs/first-boot.md) · [板卡资料](hardware/) · [历史系统和固件](EAIDK-310资料索引.md)

## 构建和发布

1. 打开 [Actions · EAIDK-310](https://github.com/Ronnie-Young/EAIDK-310/actions/workflows/images.yml)，点击 **Run workflow**，选 `main`。推送、PR、打标签和定时任务都不会触发构建。
2. 一次选定参数。默认使用 **Linux v7.4**、Lite 2G、Desktop 4G、每台运行器 4 个编译任务和 XZ 压缩。内核可填写已有的 `v7.4.x` 补丁版本，需与板级补丁兼容。Lite 大小可选 2G、3G、4G，Desktop 可选 4G、5G、6G。每台运行器并行数可选 2、3、4，压缩格式可选 XZ 或 Gzip。
3. GitHub 托管的 ARM64 Linux 运行器编译 U-Boot、Linux 内核和设备树，使用所选发行版的二进制软件包组装根文件系统。较大的镜像占用更多临时空间。首次启动会尝试将根分区扩到卡的剩余空间。
4. 四个任务互不取消。每个任务运行 `verify-image`，检查桌面组件是否符合所选版本，再做压缩完整性检查。四份镜像全部成功后，独立任务复核 SHA-256，向**本仓库**发布一个包含四份镜像的预发布 Release。非默认分支仅保留 Actions 临时产物，构建不全时不会发布。

Release 附带整盘镜像、`SHA256SUMS`、源码锁 `.lock`、软件包清单 `.plan` 和来源记录 `.provenance.toml`。镜像使用本次运行时的发行版软件包，每次构建的包版本可能不同。只需刷入解压后的 `.img`。**不要把签名、校验或成功构建当作上板测试。**

## 板级配置

- Linux 和 U-Boot 按 **RK3328 / ARM64** 支持 RK3228H。无 H 后缀的 RK3228 是另一颗芯片。请选用本板专用的 [DTS](hardware/linux/rk3328-eaidk-310.dts) 和 [U-Boot 配置](hardware/u-boot/configs/eaidk-310-rk3328_defconfig)。
- [boot2deb 原始板卡配置](https://github.com/gregordinary/boot2deb/blob/5adf3a18fca019251e6ed19de39f21b66c5ba7d0/devices/eaidk-310.toml)只列出 Debian Forky。本项目用 [共用板级覆盖配置](board/devices/eaidk-310.toml)增加 `trixie` 和 `resolute`，保留上游的 Linux 7.4、U-Boot 2026.10、Rockchip BL31 和 extlinux 启动方式。默认采用 U-Boot DDR 初始化。
- [构建依赖](ci/upstream.env)使用完整提交号。[工作流](.github/workflows/images.yml)仅设 `workflow_dispatch`。[构建脚本](ci/build.sh)限制在 GitHub 托管的 Linux ARM64 手动任务运行。构建任务只有读取仓库的权限，发布权限仅供独立的发布任务使用。
- 更新内核大版本时，先检查 [内核补丁范围](hardware/patches/series/rk3328-fixes.toml)、配置片段和两套锁。当前版本锁从上游 EAIDK-310 配置派生，发行版字段分别指向 Ubuntu 和 Debian。若手选补丁版本，云端重算来源锁，实际版本随 Release 提供。

## 许可与来源

原创代码、配置与文档使用 [MIT + NO CLAUDE · MITNC-1.0](LICENSE)。此许可包含对特定主体的排除条款。仓库公开可读。第三方板级文件、公开教程、Linux、U-Boot、固件和发行版软件包各自适用原许可，详见[来源和许可](THIRD_PARTY.md)。这是社区项目，未获得厂商认证。

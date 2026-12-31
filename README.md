# OPEN AI LAB EAIDK-310 · ARM64

为 **EAIDK-310-P0 / RK3228H** 构建可写入 microSD 卡的 Linux 镜像。一次手动操作，在同一个 GitHub Actions Run 中并行生成四份镜像。Ubuntu 和 Debian 各自维护发行版目录和版本锁，共用板级配置。

**实验性适配。** 四份镜像均待实板验证。准备一张空闲的 TF 卡，先保留 eMMC。上游在相近配置上验证过以太网、HDMI 和 USB 输入。AP6255 的固件和板级校准文件尚未配齐，请勿依赖 Wi-Fi、蓝牙、音频或 USB 3.0 满速。

## 首次启动与默认账号密码

**无屏使用选 Lite，接网线即可通过 SSH 首次改密。** 请先核对 [Release](https://github.com/Ronnie-Young/EAIDK-310/releases) 说明。下表适用于标明 **First login over wired SSH** 的新镜像，Lite 和 Desktop 通用。**第 2、3 版没有公开初始密码**，详见[旧版说明](docs/first-boot.md#第-23-版旧镜像)。

| 系统 | 用户名 | 初始密码 | SSH 命令，将 IP 换成实际地址 |
| --- | --- | --- | --- |
| [Ubuntu 26.04 LTS](ubuntu/26.04/) | `ubuntu` | `ubuntu` | `ssh -t ubuntu@IP` |
| [Debian 13](debian/13/) | `debian` | `debian` | `ssh -t debian@IP` |

1. **只在隔离、可信的局域网首次上电。** 初始密码是公开的，能访问 SSH 的人都可能先改密码。请勿提前开放公网访问或转发端口。
2. 断电插入写好系统的 TF 卡，接好网线再上电。**若 eMMC 仍是原厂引导，按住 MASKROM，按下再松开 RESET，最后松开 MASKROM。** 每次重启都可能需要重复。直接插卡上电通常仍进原厂系统。进入本项目 U-Boot 后，默认先尝试 TF，再尝试 eMMC。
3. 支持 mDNS 的局域网可用 `ssh -t ubuntu@eaidk-310.local` 或 `ssh -t debian@eaidk-310.local` 连接当前源码构建的镜像。也可在路由器的 DHCP 租约中查找 `eaidk-310`，用上表命令连接。输入初始密码，看到 `Current password:` 时再输入一次初始密码，然后输入两次自己的新密码。密码不回显。若连接断开，用新密码重新登录。`sudo` 也用新密码。
4. Desktop 也可以在开机的 **LightDM 图形登录界面**选择用户，输入初始密码，按提示改密后进入 Xfce。SSH 和图形界面共用一个账户，从任一入口改过一次，另一边直接用新密码。

当前源码在网口建立物理连接时点亮绿灯，收发时黄灯闪烁。交互式 SSH 登录后显示镜像编号、系统版本、网卡、CPU、内存、根盘及 `/boot`、`/tmp` 的挂载情况。用 `board-status` 随时刷新。参见[无屏启动排查](docs/first-boot.md#无屏启动排查)。日常软件包更新使用 [APT](docs/first-boot.md#日常软件包更新)。

## 识别镜像版本

在 [Release 的 Assets](https://github.com/Ronnie-Young/EAIDK-310/releases) 和本地下载目录直接看文件名中的 **`build-运行序号.尝试次数`**。例如，同一款 Ubuntu Lite 镜像的两次独立构建会得到以下文件名。

~~~text
eaidk-310-build-5.1-ubuntu-26.04-lite-arm64-linux-v7.4.img.xz
eaidk-310-build-6.1-ubuntu-26.04-lite-arm64-linux-v7.4.img.xz
~~~

第 5 次运行重跑后，新生成的文件带 `build-5.2`。解压后的 `.img` 也保留编号。登录后运行 **`board-status --version`** 核对镜像编号、发行版、Lite 或 Desktop、源码提交和构建链接。迁移同一个系统后两边的编号相同，用 `board-status` 的 `Root` 行区分 TF 和 eMMC。详见[编号规则](docs/first-boot.md#核对镜像和运行中的系统)。

## 镜像选择

四版默认英文、UTC、有线 DHCP 和 SSH。参考 [Raspberry Pi OS 的版本划分](https://www.raspberrypi.com/software/operating-systems/)，按用途分为两类。

- [Lite](profiles/lite/) 只带命令行和基本工具，适用 1 GB 内存的开发板、SSH 和后台服务。
- [Desktop](profiles/desktop/) 采用 Xfce + X11 和 LightDM，带 Xfce Terminal、Thunar、Mousepad 和 GNOME Web（Epiphany）。不配置自动登录，不预装办公套件。板上内存有限，建议少开浏览器标签。

[下载已发布镜像](https://github.com/Ronnie-Young/EAIDK-310/releases) · [启动、登录与排查](docs/first-boot.md) · [安装系统与启动顺序](docs/emmc.md) · [板卡资料](hardware/) · [历史系统和固件](EAIDK-310资料索引.md)

## 安装系统与启动顺序

**从 TF 迁移到 eMMC 时，默认的 `auto` 会优先尝试 TF，拔卡后从 eMMC 启动。** 首次安装会清空 eMMC 并写入本项目的 U-Boot。此后插拔卡前先关机断电。插卡启动本身不会安装或覆盖 eMMC。[启动顺序设置](docs/emmc.md#启动顺序)

用新镜像从 TF 卡启动后，先运行 **`sudo install-system --plan`**，预览目标盘、将删除的分区和新布局。确认备份后运行 **`sudo install-system`**。默认迁移当前系统，也能用校验过的 Release 全新安装。支持 TF 与 eMMC 双向迁移，可自定 `/boot`、`/tmp` 和 Swap，根分区使用剩余空间。USB 可作副本，当前引导器无法从 USB 启动。

**写入会清空目标盘。** 各阶段均显示当前动作和耗时，数据传输还显示进度条、速度、处理量和预计剩余时间。格式化原卡需成功从 eMMC 启动后再次确认。**`sudo set-boot`** 可切换 TF 优先（默认）和 eMMC 优先，原厂引导不读取这些设置。[完整操作与恢复步骤](docs/emmc.md)

在 8 GB 介质上建议先让 `/boot` 与根分区共享空间，`/tmp` 跟随系统默认值。需要隔离容量时，在迁移预览中选择 `2 Custom partitions`。详见[分区选择](docs/emmc.md#容量与分区)。

## 板端内存管理

用当前源码构建的 Ubuntu 和 Debian 的 Lite、Desktop 镜像都内置内存管理工具。登录后运行 **`sudo set-memory`** 打开英文菜单，查看 RAM、Swap、CMA 以及当前和下次启动的方案。用方向键和回车选择，按 `S` 看详细统计，按 `M` 调整 CMA，按 `Q` 取消或退出。[菜单预览与操作说明](docs/memory-manager.md#交互菜单)

默认仅启用按需分配的 LZ4 ZRAM，逻辑容量为实际内存的 50%。在板端用 `sudo set-memory` 选择 A（ZRAM 加低优先级磁盘 Swap）、B（ZSWAP 加磁盘 Swap）或 [C（实验性压缩写回）](docs/memory-manager.md#方案-c-实验性压缩写回)。**C 默认关闭，会覆盖指定分区的数据，必须使用独立的空白分区并再次确认。** 设置在重启后生效，CMA 单独调整。[内存规划与实测方法](docs/memory-plan.md)

## 构建和发布

1. 打开 [Actions · EAIDK-310](https://github.com/Ronnie-Young/EAIDK-310/actions/workflows/images.yml)，点击 **Run workflow**，选 `main`。推送、PR、打标签和定时任务都不会触发构建。
2. 默认使用 **Linux v7.4**、每台运行器 4 个编译任务和 XZ 压缩。内核可填写已有的 `v7.4.x` 补丁版本，需与板级补丁兼容。每台运行器并行数可选 2、3、4，压缩格式可选 XZ 或 Gzip。无需填写镜像容量。`trim_kernel` 默认关闭，勾选后四个版本共用[板级裁剪配置](board/fragments/device/eaidk-310.config)，限制到 4 核，默认 CMA 调为 128 MiB，关闭板上没有的 PCIe、原生 SATA、其他平台 GPU 和多种服务器控制器。保留 USB 存储和网卡、板载以太网、HDMI、Lima、音视频和内存管理。
3. 公共任务在 GitHub 的 ARM64 运行器上准备引导程序和内核。默认勾选 `reuse_board`。若工作流校验代码变化，会尝试同一内核版本、同一裁剪选项的旧缓存。仅当 `boot2deb` 确认内核和 U-Boot 均匹配时才复用。取消勾选可强制本轮全新编译一次，四份镜像仍会共用这一次的结果。随后四个任务并行组装各自的根文件系统。
4. 四个任务互不取消。每个任务运行 `verify-image`，检查版本、桌面组件和登录策略，并在解压副本的隔离回环网络中测试首次 SSH 强制改密和新密码重连。Desktop 还检查图形启动目标、LightDM 和 PAM 配置。实板网口、启动和图形交互仍需上板验证。四份镜像全部成功后，独立任务复核 SHA-256，向**本仓库**发布一个包含四份镜像的预发布 Release。非默认分支仅保留 Actions 临时产物，构建不全时不会发布。

四个版本各自按实际内容计算整盘镜像大小。[共用配置](board/base.toml)使用 `fit+5%`，给 ext4 留出约 5% 的首启写入空间。发布说明列出各镜像解压后、扩容前的大小。首次启动会自动将根分区和文件系统扩展到当前 TF 卡或 eMMC 的剩余可用空间，详见[容量检查](docs/first-boot.md#自动扩容)。

本工作流向 Release 上传 **4 个压缩镜像和 1 份带发布编号的校验清单**，例如 `SHA256SUMS-build-5.1.txt`。从同一份发布说明下载所需镜像与清单，[校验后再写卡](docs/first-boot.md#校验与写卡)。[GitHub 会自动附上两个源码包](https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases)，刷机无需下载。**镜像通过离线检查后仍需实板验证。**

每次构建的包版本可能不同。排查构建问题时，可在对应 Actions Run 的 `verified-*` 产物中查看镜像编号记录 `.release`、源码锁 `.lock`、软件包清单 `.plan` 和来源记录 `.provenance.toml`。工作流设置的保留期为 5 天。

## 四份镜像怎样复用内核

```mermaid
flowchart LR
  H["共享 ARM64 构建<br/>Linux · DTB · 模块 · U-Boot"] --> UL["Ubuntu Lite"]
  H --> UD["Ubuntu Desktop"]
  H --> DL["Debian Lite"]
  H --> DD["Debian Desktop"]
  UL --> R["核对四份镜像<br/>发布一个 Release"]
  UD --> R
  DL --> R
  DD --> R
```

构建器将工具链和打包环境纳入缓存标识。[仓库补丁](ci/boot2deb-shared-host.patch)仅对本板的 Resolute 配方指定 Debian Trixie 作为编译及打包环境，使硬件包与 Debian 版一致。Ubuntu 根文件系统仍从 Ubuntu 获取软件包，使用自己的密钥、网络设置和 initramfs。桌面软件、用户账户和根文件系统不在共享包内。

公共任务核对两个版本锁的硬件字段，运行 `--stage kernel` 和 `--stage uboot`，随后为四个组合逐一执行 `why-rebuild`。只有两项都命中时，才把编译结果与构建器封装成同一 Run 的中间产物。下游通过 SHA-256 核实来源，并再次确认缓存命中。若想复核最终镜像，可查看每份 `.provenance.toml` 里的 `restored_nodes`，其中 `kernel` 与 `uboot` 都应为 `restored`。

## 板级配置

- Linux 和 U-Boot 按 **RK3328 / ARM64** 支持 RK3228H。无 H 后缀的 RK3228 是另一颗芯片。请选用本板专用的 [DTS](hardware/linux/rk3328-eaidk-310.dts) 和 [U-Boot 配置](hardware/u-boot/configs/eaidk-310-rk3328_defconfig)。
- [CPU 型号补丁](hardware/linux/101-eaidk-310-cpu-name.patch)只在板型和 Cortex-A53 标识匹配时向原生 ARM64 的 `/proc/cpuinfo` 提供 `RK3228H Cortex-A53`。可运行 `grep -m1 'model name' /proc/cpuinfo` 检查。读取该字段的[监控软件](https://github.com/aristocratos/btop/blob/v1.4.6/src/linux/btop_collect.cpp#L391-L420)可据此识别，频率仍按运行时数据获取。镜像不预装 btop 或个人配置。
- [boot2deb 原始板卡配置](https://github.com/gregordinary/boot2deb/blob/5adf3a18fca019251e6ed19de39f21b66c5ba7d0/devices/eaidk-310.toml)只列出 Debian Forky。本项目用 [共用板级覆盖配置](board/devices/eaidk-310.toml)增加 `trixie` 和 `resolute`，保留上游的 Linux 7.4、U-Boot 2026.10、Rockchip BL31 和 extlinux 启动方式。默认采用 U-Boot DDR 初始化。
- [构建依赖](ci/upstream.env)使用完整提交号。[工作流](.github/workflows/images.yml)仅设 `workflow_dispatch`。[构建脚本](ci/build.sh)限制在 GitHub 托管的 Linux ARM64 手动任务运行。构建任务只有读取仓库的权限，发布权限仅供独立的发布任务使用。
- 更新内核大版本时，先检查 [内核补丁范围](hardware/patches/series/rk3328-fixes.toml)、配置片段和两套锁。当前版本锁从上游 EAIDK-310 配置派生，发行版字段分别指向 Ubuntu 和 Debian。若手选补丁版本，云端重算来源锁，实际版本见对应 Run 的构建记录。

## 许可与来源

原创代码、配置与文档使用 [MIT + NO CLAUDE · MITNC-1.0](LICENSE)。此许可包含对特定主体的排除条款。仓库公开可读。第三方板级文件、公开教程、Linux、U-Boot、固件和发行版软件包各自适用原许可，详见[来源和许可](THIRD_PARTY.md)。这是社区项目，未获得厂商认证。

# EAIDK-310 的两版镜像与 1 GB 内存方案

**容量评估和可选参数。** [内存管理工具](memory-manager.md)内置于四种新镜像。内核裁剪、显示和 CMA 参数仍待实板验证。适用于 OPEN AI LAB EAIDK-310-P0、RK3228H、1 GB LPDDR3。当前参考版本为 [Linux 7.4 的第二轮构建](https://github.com/Ronnie-Young/EAIDK-310/actions/runs/52680974080)。云端检查覆盖构建产物，实际内存、显示和解码表现仍需实板测量。

## 版本取舍

Ubuntu 26.04 LTS 与 Debian 13 各保留 Desktop 和 Lite。同一次构建共用 Linux、DTB、模块和 U-Boot。每次运行只构建一份板级产物，再并行打包四个根文件系统。

| 项目 | Desktop | Lite 命令行 |
| --- | --- | --- |
| 基础系统 | 英文、UTC、SSH、网络与基本工具 | 同左 |
| 图形环境 | Xfce、X11、LightDM、GNOME Web | 无图形会话，保留 HDMI 控制台和驱动 |
| Ubuntu 构建下载包数 / XZ 镜像 | 593 / 322.3 MiB | 253 / 162.0 MiB |
| Debian 构建下载包数 / XZ 镜像 | 544 / 319.7 MiB | 200 / 139.2 MiB |
| 第 2 版解压后的整盘镜像（历史数据） | 4 GiB | 2 GiB |
| 空闲占用的粗略规划范围 | 350～600 MiB，未启动浏览器 | 100～200 MiB，无其他业务 |
| 建议空闲验收目标 | 登录 Xfce 后可用内存至少 400 MiB | 登录控制台后可用内存至少 700 MiB |

下载项取自构建日志，文件大小取自[第 2 版 Release](https://github.com/Ronnie-Young/EAIDK-310/releases/tag/eaidk-310-v7.4-52680974080.1)。后续构建按各自内容计算镜像大小，首次启动再[自动扩容](first-boot.md#自动扩容)。最后两行是容量规划假设和期望目标，均未实测。桌面登录后打开网页、摄像头或视频时还需额外内存。解压容量包括空闲空间，不能据此推算运行内存或已占用的文件系统空间。

当 Server 与 Lite 的内核、软件和启动服务相同时，额外发布一版没有运行时收益。按现有 Lite 大小再打包一对，单次发布会多约 301 MiB 和两个打包任务。将来若有专门的无显示产品、只读根文件系统或明确的服务清单，再评估是否值得分版。只改变内存参数无需增加镜像。

## 共用内核的取舍

手动构建时勾选 `trim_kernel` 可启用[裁剪片段](../board/fragments/device/eaidk-310.config)。默认关闭，沿用上游配置便于对照。裁剪后 `NR_CPUS=4`，关闭 NUMA，启用 PSI，CMA 默认 128 MiB。两种配置均有[云端驱动检查](../ci/check-kernel.sh)，都能在板端切换 CMA 和交换策略。

以下取舍依据[公共构建任务](https://github.com/Ronnie-Young/EAIDK-310/actions/runs/52680974080/job/163034716917)产物里的最终 `.config`，以及[板级硬件记录](../hardware/README.md)和[设备树](../hardware/linux/rk3328-eaidk-310.dts)。

- 其他平台大多已经关闭。保留 `ARCH_ROCKCHIP`，裁剪时去掉剩余的 `ARCH_ASPEED` 和 `ARCH_GOOGLE`。将 `NR_CPUS` 从 256 调至 4，关闭单节点板无需的 NUMA，保留 SMP、调频和温控。最大 CPU 数不等于实际分配了 256 份完整运行内存。
- 移除板上没有的原生 PCIe NVMe、ATA/AHCI、企业 RAID、光纤通道、服务器网卡和其他 GPU 驱动。参考构建的 `BLK_DEV_NVME`、`SATA_AHCI`、`DRM_PANTHOR` 内建，`MEGARAID_SAS`、`SCSI_QLA_FC`、`IXGBE` 等为模块。去掉从未加载的模块主要减少编译和存储成本。
- 保留 eMMC、TF、RK805 供电、时钟、以太网、USB 2/3、U 盘和 USB 硬盘盒、常见 USB 网卡、摄像头、串口、GPIO、I²C、SPI、音频、HDMI、Lima、Rockchip IOMMU 和视频解码驱动。USB 硬盘盒走 USB 桥接时仍需 [SCSI、BLK_DEV_SD、USB_STORAGE、USB_UAS](https://github.com/torvalds/linux/blob/87b69755cfd30f028f8f8822a7f1ea88036f7d88/drivers/usb/storage/Kconfig#L8-L23)。保留无线驱动，AP6255 固件和校准仍待补齐。
- 保留常用文件系统、网络过滤、命名空间、cgroup、容器基础支持和安全配置。应检查解析依赖后的最终配置和实际设备绑定，不能仅用某次开机的 `lsmod` 推断可删除的驱动。

## 通用起点与可切换参数

首选两版均使用 **128 MiB CMA、按需分配的 LZ4 ZRAM Swap、1080p 优先**。CMA、交换方式和显示模式独立选择。任何一项切换都可共用同一版内核。

### 连续物理内存

| 场景 | 启动参数 | 使用建议 |
| --- | --- | --- |
| 长期无显示、无视频采集 | `cma=64M` | 验证常用 USB、存储和网络后再采用 |
| 用途未定、普通 1080p | `cma=128M` | 两版首测值，保留控制台、显示与媒体能力 |
| 4K、并发解码或多摄像头 | `cma=256M` | 用目标分辨率和并发数测试，依据失败日志调整 |
| 回到本次参考配置 | `cma=384M` | 在相同负载下对照，去掉覆盖项恢复当次构建默认值 |

[CMA](https://developer.toradex.com/software/linux-resources/linux-features/contiguous-memory-allocator-cma-linux/) 在启动时建立连续区域，空闲页可以承载可迁移数据。将 384 MiB 调到 128 MiB 可减少不可迁移分配面临的区域限制，不能算作新增 256 MiB 空闲内存。暂不推荐 `cma=0`。

[RK3328 的 VPU、解码器和显示控制器](https://github.com/torvalds/linux/blob/87b69755cfd30f028f8f8822a7f1ea88036f7d88/arch/arm64/boot/dts/rockchip/rk3328.dtsi#L714-L770)有 IOMMU 描述。[显示驱动](https://github.com/torvalds/linux/blob/87b69755cfd30f028f8f8822a7f1ea88036f7d88/drivers/gpu/drm/rockchip/rockchip_drm_gem.c#L180-L191)能在 IOMMU 和 DMA 分配路径间选择。显示内存总量不能直接当成所需 CMA 容量。

### 交换方式

内核保留 `CONFIG_SWAP=y`、`CONFIG_ZRAM=m` 和 `CONFIG_ZSWAP=y`。参考内核默认开启 ZSWAP，ZRAM 支持 LZ4。参考 Release 尚未预装管理工具，以下为建议策略。工具启动时直接配置内核接口。

| 选择 | ZRAM | 磁盘交换空间 | 启动选项与调优起点 |
| --- | --- | --- | --- |
| 默认 | `ram / 2`，LZ4，优先级 100 | 无 | `zswap.enabled=0`，`vm.swappiness=100` |
| 偶发峰值 | 同上 | 可选 512 MiB，优先级 10 | `zswap.enabled=0`，从 `vm.swappiness=60` 开始观察慢存储写入 |
| 常用磁盘交换 | 关 | 512 MiB 起，按空间调整 | `zswap.enabled=1 zswap.max_pool_percent=10`，`vm.swappiness=60` |

管理器默认只启用 ZRAM。用户选择含磁盘的模式后，优先使用安装时指定的独立交换分区，否则在 ext4 根文件系统建立专用文件。优先级先选择 ZRAM，无法保证磁盘永不写入。ZSWAP 是交换页的前置压缩缓存，后端已是 ZRAM 时再加它可能多做一次解压和重压。参数切换建议在重启时生效，避免低内存状态下强行关闭正在使用的交换设备。

板端可用 `set-memory plan --mode hybrid --zram 50% --swap 512MiB` 预览混合策略。管理器直接控制 ZRAM，请勿同时启用 `systemd-zram-generator`。

`ram` 以实际 `MemTotal` 计算。逻辑容量可改为 `ram / 4` 或 `ram / 2`，启动时不会一次占用该容量。观察 `zramctl` 的 DATA 与 TOTAL 差值评估收益。例如 DATA 为 300 MiB、TOTAL 为 170 MiB 时，存放这些页约少用 130 MiB。难压缩数据可能几乎没有收益。不要将逻辑容量直接加到物理内存上。

参考 [ZRAM](https://docs.kernel.org/admin-guide/blockdev/zram.html)、[ZSWAP](https://docs.kernel.org/admin-guide/mm/zswap.html)、[zram-generator 参数](https://manpages.debian.org/trixie/systemd-zram-generator/zram-generator.conf.5.en.html)和 [swappiness](https://docs.kernel.org/admin-guide/sysctl/vm.html#swappiness)。

### 显示和后台服务

- 支持时优先选 1080p60。内核控制台可试 `video=HDMI-A-1:1920x1080@60`，先确认连接器名称和显示器支持。移除该项恢复自动协商。桌面还需在 Xfce 显示设置里确认，X11 可能重新选取模式。无屏使用可直接不接 HDMI，保留首次登录能力。
- 32 位像素下，1080p 和 4K 的单帧约为 7.9 和 31.6 MiB。60 Hz 连续扫描的理论读取量约为 0.50 和 1.99 GB/s，未计桌面合成或解码。参见[板级显示记录](../hardware/device-ref/rk3328/display-reference.md#the-bandwidth-cost-of-4k)。
- Lite 不启动显示管理器、桌面和浏览器。Desktop 建议关闭会话自动恢复，默认不预载浏览器，关闭窗口合成和大文件缩略图作为低内存选项。两版都限制运行时日志占用，保留 SSH、网络、首次登录及必要系统服务。

### 参数入口和验证

用 `sudo set-memory` 在板端调整交换方式、容量、换页倾向和 CMA，重启生效。显示模式默认由显示器协商。

本项目使用 [boot2deb 的 extlinux 生成器](https://github.com/gregordinary/boot2deb/blob/5adf3a18fca019251e6ed19de39f21b66c5ba7d0/loaders/extlinux/overlay/boot/mk_extlinux#L73-L94)。实板切换前备份可启动的卡和原参数，保留现有 `KERNEL_CMDLINE` 的 `rootwait` 等其他参数。在 `/etc/boot2deb/board.conf` 里替换相应选项，避免同名参数重复。由板上的 `sudo /boot/mk_extlinux` 重新生成菜单，核对 `/boot/extlinux/extlinux.conf` 后重启。只编辑生成的菜单，后续可能被覆盖。推荐使用管理器的 `cma` 命令更新启动选项，详见[操作指南](memory-manager.md)。

同一张板、同一发行版、相同显示模式和外设下进行对照。完成首次扩容与登录后重启，空闲两分钟记录一次，再按实际使用运行浏览器、解码和摄像头。每次只改一个变量，记录负载峰值和停止后的恢复情况。以下命令只读，供板端采样。

```sh
uname -r
cat /proc/cmdline
grep -E '^(MemTotal|MemAvailable|SUnreclaim|KernelStack|PageTables|SwapTotal|SwapFree|CmaTotal|CmaFree|Zswap|Zswapped):' /proc/meminfo
cat /proc/swaps
if command -v zramctl >/dev/null; then zramctl; fi
if test -r /sys/module/zswap/parameters/enabled; then cat /sys/module/zswap/parameters/enabled; fi
if test -r /proc/pressure/memory; then cat /proc/pressure/memory; fi
grep -E '^(pswpin|pswpout|oom_kill|allocstall.*|compact_fail|cma_alloc_fail) ' /proc/vmstat
df -h /
```

以 [MemAvailable](https://docs.kernel.org/filesystems/proc.html) 和应用响应为主，同时看换页和 OOM 计数的增量。参考内核未启用 `CONFIG_PSI`，裁剪配置开启它以获取[内存压力停顿信息](https://docs.kernel.org/accounting/psi.html)。`CmaFree` 偏低本身不足以判定 CMA 太小。可复现的连续分配失败、花屏或视频启动失败才值得结合内核日志逐档上调并复测。

# 在 TF 卡、eMMC 和 USB 存储之间安装系统

适用于本仓库内置 `install-system` 和 `set-boot` 的 Ubuntu、Debian 镜像。**仍待实板验证。写入会清空整个目标盘，包括原厂引导、所有分区和文件。** 先从 [TF 卡启动](first-boot.md)，测试供电、串口、网络、键盘和恢复卡，另行备份目标盘及重要数据。

## 从 TF 卡迁到 eMMC

先在板子上登录，停掉数据库、包管理器和其他正在修改文件的应用。尽量从本地控制台操作。下面的命令只查看当前系统或预览方案。

~~~bash
findmnt -no SOURCE /
lsblk -o PATH,MODEL,TYPE,SIZE,FSTYPE,PARTLABEL,MOUNTPOINTS
swapon --show
sudo install-system --plan
~~~

1. 选择 `1 Migrate current system`，这是默认项。工具保留当前用户、密钥、安装的软件和本机配置。它按文件复制，跳过临时文件、受管的交换文件、其他挂载的文件系统和之前的格式化请求。正在变化的文件无法保证具有同一时间点的内容。额外挂载的业务盘要单独备份。
2. 选可用列表中的 **eMMC**，对照型号、整盘路径和容量。不要凭 `mmcblk0` 或 `mmcblk1` 的编号猜测。工具会排除当前根盘、只读盘、已挂载的盘、活动交换盘和被其他设备占用的盘。桌面自动挂载时请先卸载目标的各个分区。安装支持 512 字节逻辑扇区的板载 eMMC、TF 卡和 USB 大容量存储设备。
3. 选 `1 Automatic` 或 `2 Custom partitions`。写 eMMC 时默认 `auto`，插着可引导 TF 卡时先试卡。默认保留源卡。
4. 在 `WRITE PLAN` 核对正在运行的介质、安装来源、目标、将移除的分区、新分区的用途和大小、文件量、启动偏好和源卡处理方式。预览在此结束，不写目标盘。若目标要保留原厂系统，至此停止。
5. 确认已备份后运行 **`sudo install-system`**，重新选择并核对。只有完整输入屏幕要求的 `ERASE` 和整盘路径才会开始写盘。输入其他内容取消。开始写入后不要断电或拔盘。
6. 等到 `Complete`。执行 `sudo poweroff`，断电拔出 TF 卡，再上电验证 eMMC。运行下列命令，检查根盘、分区、存储余量和交换情况。确认可正常登录、工作和重启后再考虑清空原卡。

~~~bash
findmnt -no SOURCE /
lsblk -o PATH,TYPE,SIZE,FSTYPE,PARTUUID,MOUNTPOINTS
df -h / /boot /tmp
set-memory status
sudo set-boot status
~~~

**反向迁移**时，从 eMMC 启动，插入空闲 TF 卡，运行同一工具选择 TF 卡。写卡不会重设 eMMC 的启动偏好。USB 可作系统副本，当前板级 U-Boot 缺少 USB 主机启动支持，不能直接从 USB 引导。

### 全新安装

选择 `2 Clean Release`。从[本项目的同一次发布](https://github.com/Ronnie-Young/EAIDK-310/releases)下载一个原名 `.img.xz` 或 `.img.gz` 和 `SHA256SUMS`，放在同一目录，输入镜像的绝对路径。仅使用可信来源的配套文件。工具核对 SHA-256，解压并只读挂载原始系统，沿用下方的目标布局。当前账户、SSH 密钥和应用不会迁入。

**迁移当前系统**保留已经修改过的密码。**全新安装**按所选 Release 的说明首次登录。新版可在可信隔离网络用 SSH 强制改密，Desktop 也可在图形界面改密，详见[开机与登录](first-boot.md#开机与登录)。

解压默认使用镜像所在盘，至少要留出解压后整盘大小再加 256 MiB。空间不足时可指定另一块已挂载的存储，例如 `sudo install-system --scratch /mnt/work`。临时文件在退出时清理。不要用内存盘或打算覆盖的介质。预览全新安装也需要临时解压空间。

## 容量与分区

源卡容量不决定目标容量。即使 TF 卡有 128 GiB，只要系统文件、文件系统开销、所选分区和写入余量能装入 8 GB eMMC，就能规划迁移。空间估计保守，包含小文件和元数据开销。容量不足会在清盘前退出。对复制中的新增数据仍需自行预留空间。

| 用途 | 自动布局 | 自定义布局 |
| --- | --- | --- |
| 引导区 | 前 16 MiB 内保留 Rockchip 引导和 1 MiB FAT 配置分区 | 同左，位置固定 |
| `/boot` | 放在根分区 | `root` 或独立 ext4，最小 128 MiB，另需装下所有引导文件并为升级留空间 |
| `/tmp` | 系统默认 | `default`、`ram:128M` 这样的 tmpfs 上限（16～512 MiB）或独立 ext4（至少 32 MiB） |
| Swap | 由 [set-memory](memory-manager.md) 管理，新系统默认使用 ZRAM | `managed` 或独立交换分区（16～4096 MiB），选择独立分区后默认使用方案 A |
| `/` | 最后一个 ext4 分区，自动使用余下空间 | 同左 |

大小用整数，`256M` 表示 256 MiB，`1G` 表示 1024 MiB。系统为目标生成新 PARTUUID，更新 `/etc/fstab` 和所有 extlinux 启动项，支持把 `/boot` 移入或移出根分区。独立 Swap 由 `set-memory` 统一管理，[GPT 的 no-auto 位](https://uapi-group.org/specifications/specs/discoverable_partitions_specification/#partition-attribute-flags)避免开机时另一项服务提前启用。已授权的实验性写回分区不会被迁移到新盘，须自行重新配置。

## 进度和中断

整个流程会显示当前动作与总耗时。扫描文件、检查设备、创建分区和文件系统、同步和卸载等步骤会更新阶段耗时。校验、解压、复制、关键文件检查和引导区读写按各自的字节数显示进度条、百分比、处理量、平均速度与预计剩余时间。解压按压缩输入计量，文件复制按逻辑文件数据计量。速度受缓存和稀疏文件影响，百分比到 100% 只表示本阶段结束。

文件写入后会同步并核对启动配置、内核、initramfs、DTB 和管理工具，再写入和回读 U-Boot，最后写一级引导。检查不覆盖所有用户文件。如果断电、失败或中断，保留原介质，从已知可用的系统启动后重新安装。已清掉的目标分区不会自动回滚。

## 启动顺序

本项目的 [U-Boot 补丁](../hardware/u-boot/0002-eaidk-310-boot-order.patch)在每次启动读取偏好，适用于装有这版引导且 eMMC 的 `b2d-seed` 分区可用的设备。运行 `sudo set-boot` 打开菜单，或直接指定下列参数。修改需要确认，下一次开机生效。

| 命令 | 效果 |
| --- | --- |
| `sudo set-boot status` | 显示本次根盘和 eMMC 上保存的策略 |
| `sudo set-boot auto` | 默认，先试 TF，找不到可引导系统再试 eMMC |
| `sudo set-boot tf` | 与 `auto` 同序，仍允许回退 eMMC |
| `sudo set-boot emmc` | 先试 eMMC，找不到可引导系统再试 TF |

[BootROM 的介质顺序](https://github.com/gregordinary/boot2deb/blob/5adf3a18fca019251e6ed19de39f21b66c5ba7d0/docs/src/boards/eaidk-310.md)固定，原厂引导不会读取本项目设置。必要时按[首次启动说明](first-boot.md#开机与登录)用 MASKROM 和 RESET 从卡启动。进入本版 U-Boot 后，[引导扫描](https://docs.u-boot.org/en/latest/develop/bootstd/overview.html#boot-targets)才会使用上述顺序。内核已接管后发生的死机、挂载失败或登录失败无法触发此回退。

若 eMMC 优先且需要临时进卡，在 TF 卡的 `B2D-SEED` FAT 分区根目录创建空文件 `RESCUE.TF`，再插卡启动。移除此文件即可恢复 eMMC 上保存的偏好。维护完成后妥善保管启动卡。

## 可选的源卡格式化

TF 写 eMMC 时可选 `Offer to format this TF AFTER booting eMMC`，默认 `no`。选 `yes` 只会在新装的 eMMC 上保存待办记录。**运行中的源卡不会被格式化，重启也不会自动清卡。**

从 eMMC 成功启动并验证文件后，再插回原卡。先卸载原卡所有分区，运行 `sudo install-system finish`。工具比对当前 eMMC、根分区、原卡身份和旧分区，再显示将删除的分区和新容量。只有按提示完整输入 `FORMAT` 和原卡路径，才会将其重建为单个 ext4 数据分区 `DATA`。换卡、从旧卡启动或设备被占用时拒绝执行。放弃格式化可运行 `sudo install-system cancel`，只移除待办记录。

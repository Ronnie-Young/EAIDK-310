# set-memory 板端内存管理工具

适用于本项目 Ubuntu 26.04 和 Debian 13 的 Desktop、Lite 镜像。菜单和状态输出为英文。只在实际 EAIDK-310 上修改设置，管理器通过设备树检查板型。工具以 Bash 和 Linux 系统工具实现，启动任务完成后没有常驻管理进程。

## 系统内置

当前源码构建的四种镜像都通过[板级目录](../board/devices/eaidk-310/overlay/)内置 `/usr/local/bin/set-memory` 和 systemd 启动配置。刷入镜像并完成首次登录后，直接运行以下命令。

```sh
sudo set-memory
```

首次启动默认启用 LZ4 ZRAM，逻辑容量为实际 RAM 的一半。默认不创建磁盘交换文件，不改动 CMA，方案 C 的写回定时器保持关闭。通过 [`sudo install-system`](emmc.md) 选了独立 Swap 分区时，默认方案改为 A。`set-memory` 核对分区标识、标签和归属盘后直接管理该分区。纯磁盘模式、A 和 B 都不会再创建交换文件，改用纯 ZRAM 或关闭时保留分区。分区大小在安装时确定，`--swap` 仅适用于交换文件。方案 C 需要另一块专用空分区。

## 交互菜单

在板端运行 **`sudo set-memory`**。下面用模拟数据展示菜单。`Active` 是当前运行的方案，`Next boot` 是下次启动计划。星号标出已配置的方案，箭头标出光标位置。图中光标移到了 A，已保存的方案仍为 ZRAM。

```text
  SET MEMORY   /   EAIDK-310
  -------------------------------------------------------------------
  RAM   [##########..............]     384 /   960 MiB    40%
  SWAP  [##......................]      48 /   480 MiB    10%
  CMA   128 MiB total, 115 MiB free

  Active     ZRAM only
  Next boot  ZRAM 50%
  -------------------------------------------------------------------
  SWAP POLICY   * Saved setting

   * [1] ZRAM only     Compressed RAM only (default)
     [2] Disk only     Swap on the system drive
  >  [A] Hybrid        ZRAM first, disk as fallback
     [B] ZSWAP         Compressed cache for disk swap
     [C] Writeback     EXPERIMENTAL / dedicated partition
     [5] Off           Disable managed swap
  -------------------------------------------------------------------
  [S] Details    [M] CMA    [R] Reset    [?] Help    [Q] Quit

  Up/Down + Enter or shortcut
```

- 上下方向键移动，回车打开选项，也能直接按括号里的键。空格刷新。窄于 72 列时简化说明。纯文本终端或启用 `NO_COLOR` 时，输入选项后按回车，直接回车刷新。
- `S` 查看交换设备、压缩率、内存池开销和下次启动计划。`M` 单独设置 CMA。`R` 恢复默认交换方案，保留 CMA。`?` 打开帮助。`Q` 退出主菜单。
- 编辑时回车保留方括号里的值，输入 `q` 后回车取消。输入错误可原地重试。核对 `Saved` 和 `Proposed` 后输入小写 `yes` 保存，直接回车放弃。方案 C 还需再次输入完整分区 ID。
- RAM 用量按 `MemTotal - MemAvailable` 估算，Swap 显示已用的逻辑空间。两者不能直接相加。保存后正常重启板子，再用 `set-memory status` 确认。请勿手动运行启动服务来热切换。

## 方案和命令行

`set-memory plan` 只做预览。`sudo set-memory set` 将配置保存到 `/etc/eaidk-memory.conf`，未指定的参数保留原值。使用 `set-memory --help` 查看所有参数。

| 模式 | 下次启动时的行为 | 建议用途 |
| --- | --- | --- |
| `zram` | 仅启用 `/dev/zram0`，LZ4，优先级 100 | 默认模式，减少写卡 |
| A · `hybrid` | ZRAM 优先级 100，另加低优先级 10 的交换文件 | 偶尔有大内存峰值 |
| `disk` | 仅启用交换文件 | 不希望消耗 CPU 压缩数据 |
| B · `zswap` | 磁盘 Swap 前启用 ZSWAP 压缩缓存，关闭 ZRAM | 有磁盘交换空间，希望减少部分写入 |
| C · `writeback` | **实验性，默认关闭**。把 ZRAM 中的冷页写回专用分区，保持压缩格式 | 仅限有空白专用分区的测试环境 |
| `off` | 关闭本工具管理的交换与 ZSWAP | 对照测试或交给其他管理器 |

以下是分别独立的示例，选择符合需求的一组。建议先预览。

```sh
set-memory plan --mode A --zram 50% --swap 512MiB
sudo set-memory set --mode A --zram 50% --swap 512MiB
```

```sh
sudo set-memory set --mode zram --zram 384M --zram-limit none --swappiness auto
sudo set-memory set --mode B --swap 1GiB --zswap 128MiB
sudo set-memory set --mode disk --swap 75% --swappiness 60
sudo set-memory set --mode off
sudo set-memory reset
```

### 容量参数

所有百分比都以板端 `/proc/meminfo` 里的 `MemTotal` 为基准，包括交换文件的大小。也支持正整数 `M`、`MiB`、`G`、`GiB`。以下是本工具针对 1 GB 设备设置的范围。

| 选项 | 默认值 | 含义 |
| --- | --- | --- |
| `--zram` | `50%` | 可换入的原始页总容量，16 MiB 至 RAM 的 200%，向下对齐到 4 KiB |
| `--zram-limit` | `none` | 压缩存储池的可选 RAM 上限，至少 16 MiB，不超过逻辑容量或实际 RAM。配得太小会使换出失败，建议保留默认 |
| `--swap` | `512MiB` | 磁盘文件大小，16～4096 MiB，向下取整到 MiB，仅磁盘相关模式创建 |
| `--zswap` | `10%` | ZSWAP 压缩池占 RAM 的最大比例，1%～50%。内核只接受整数百分比，绝对容量向下换算并在预览中显示 |
| `--budget` | `64MiB` | 仅方案 C，每次开机的写回总预算，1～4096 MiB，低于后备分区可用容量。也接受内存百分比 |
| `--swappiness` | `auto` | Linux 换页倾向，0～200。纯 ZRAM 为 100，A、B、C 和纯磁盘为 60。它不表示到达某个内存占用率才交换 |

若内核报告 `MemTotal` 为 960 MiB，`--zram 50%` 允许存放约 480 MiB 的原始页。`--zswap 128MiB` 折为 13%，约 124.8 MiB。两个参数分别属于不同模式。ZRAM 容量没有预定压缩率，也不会在启动时全额分配。

### 读懂实际收益

`status` 会读取 `/sys/block/zram0/mm_stat`。例如以下是模拟读数。

```text
Original 100.00 MiB   compressed 40.00 MiB   pool RAM 60.00 MiB
Compression 2.50:1   estimated saving 40.00 MiB (+40.0%)
```

原始数据压成 40 MiB，计入分配器碎片等后数据池用了 60 MiB。等原始页回收后，估算净省 40 MiB。该值衡量 ZRAM 池的存储效果，未扣除所有内核开销，也不代表整机可用内存一定增加同样的数值。数据难压缩时收益可能为负。还要观察 `MemAvailable`、应用响应和换页频率。

`/dev/zram0` 是用板上 LPDDR3 创建的虚拟设备，由 CPU 压缩和解压。A 给两个独立的交换设备分配优先级，不会自动迁移已压入 ZRAM 的页面。B 缓存冷页，驱逐到普通磁盘交换文件时会解压。C 使用 Linux 7.4 的 `compressed_writeback` 接口。已经移到后备分区的页面仍计入原始数据量，因此 C 模式会分别报告内存池、后备分区使用量、累计读写和剩余预算，避免把磁盘迁移误算成压缩收益。

参考 [Linux ZRAM 文档](https://docs.kernel.org/admin-guide/blockdev/zram.html)、[ZSWAP 缓存](https://docs.kernel.org/admin-guide/mm/zswap.html)、[本版 ZRAM 写回代码](https://github.com/torvalds/linux/blob/87b69755cfd30f028f8f8822a7f1ea88036f7d88/drivers/block/zram/zram_drv.c#L1090-L1111)和[交换优先级](https://man7.org/linux/man-pages/man2/swapon.2.html)。

## 方案 C 实验性压缩写回

**C 会覆盖指定分区中的数据，交换页可能包含敏感内容，压缩不提供加密。** 只用明确预留给本实验的空白 GPT 分区。无需在日常系统盘上试验。没有专用分区就继续用默认模式、A 或 B。工具不自动分区、缩容、格式化后备分区或清除已有文件系统。运行中不要拔出后备设备。

1. 在板端查看 `lsblk -o PATH,TYPE,SIZE,FSTYPE,PARTLABEL,PARTUUID,MOUNTPOINTS`。目标必须为 GPT 分区，分区名 `PARTLABEL` 等于 `EAIDK-ZRAM`，具有唯一的小写 `PARTUUID`。不要填写文件系统 UUID 或设备路径。工具检查只读标志、挂载、Swap、其他块设备占用和已有存储签名。无签名也可能有原始数据，务必先确认分区可覆盖。
2. 在 `sudo set-memory` 中选 C 或 8，指定上述分区、写入预算和 ZRAM 容量。核对提示的设备路径后再次输入完整 PARTUUID，再输入 `yes`。命令行可用下面的等价操作。预览只检查参数，保存和启动时均重新核查分区。
3. 重启后运行 `set-memory status` 和 `systemctl status eaidk-memory-writeback.timer`。不支持压缩写回或检查失败时，启动任务会报错，管理器不会擅自换用其他设备。用 `journalctl -b -u eaidk-memory.service -u eaidk-memory-writeback.service` 查看原因。

```sh
read -r -p 'Dedicated GPT PARTUUID: ' part
set-memory plan --mode C --backing "$part" --zram 50% --budget 64MiB
read -r -p 'Confirm data loss by retyping PARTUUID: ' confirm
sudo set-memory set --mode C --backing "$part" --zram 50% --budget 64MiB --confirm-writeback "$confirm"
```

C 不启用磁盘 Swap 文件和 ZSWAP。内核把后备分区用作 ZRAM 的存储空间，不会把分区大小叠加到交换总容量。每次开机在初始化 ZRAM 之前启用压缩写回，并设置按 4 KiB 计量的内核写回限额。默认 64 MiB 对应 16,384 个单位。可用 `--budget 10%` 按实际 RAM 计算。预算控制每次启动期间提交的页面数据，不是每日限额，也不代表闪存底层的实际磨损量。

当前内核没有逐页时间戳功能。启动时先标记已有页面，之后每隔至少 15 分钟写回仍标记为空闲的页，再重新标记。新页面可能要跨两个检查周期才写回。没有冷页时写入量可能为零。驱动仍按整页提交写入，压缩比例不能直接换算成节省的磁盘写入量。写入预算用完后停止定时器，重启后重新计量。

要退出 C，执行 `sudo set-memory reset` 或保存其他方案。保存时停止下一轮定时写回，原有后备分区仍可能存有正在使用的页。**正常重启并确认 C 已关闭后才能移除或改作他用。** 退出不会安全擦除旧数据。

## 磁盘文件、恢复与排查

- 没有独立 Swap 分区时，仅在明确选择 `disk`、`hybrid` 或 `zswap` 时创建 `/var/lib/eaidk-memory/swapfile`，要求该目录位于本地 ext4 根文件系统。若从卡启动且根分区在卡上，写入的是卡。若根分区在 eMMC 上，写入的是 eMMC。交换文件可能包含应用内存，权限为 0600，工具不提供磁盘加密。
- 改大小时先写完新文件再替换原文件，临时需要额外磁盘空间，并预留至少 256 MiB。写满较大的交换文件可能使首次启动变慢。混合模式下文件初始化失败时，已开启的 ZRAM 保持工作。
- 关闭磁盘模式保留旧文件。要回收空间，先选择 `off` 并重启，确认无活动 Swap，再用 `sudo set-memory purge`。它只删除本工具标记且通过检查的单链接交换文件。
- 发现已有活动 Swap 时，启动服务停止并保留外部设置。工具不执行 `swapoff -a`，不更改 `/etc/fstab`。避免其他 ZRAM 管理器同时接管设备。
- `sudo set-memory reset` 重置下次开机的交换策略。`sudo touch /etc/eaidk-memory.disabled` 可跳过今后的启动任务，移走此标记后下一次开机恢复。检查故障可运行 `systemctl status eaidk-memory.service` 和 `journalctl -b -u eaidk-memory.service`。

## 单独调整 CMA

CMA 与 Swap 分开管理。工具默认保留已有值。使用本项目的 boot2deb/extlinux 镜像时，先备份可启动的卡，再按用途执行一次 `sudo set-memory cma 128M`。可选 `64M`、`128M`、`192M`、`256M`、`384M` 和 `default`。`default` 移除显式覆盖，恢复内核默认值。

操作会更新 `/etc/boot2deb/board.conf`，调用板上 `/boot/mk_extlinux` 重新生成 `/boot/extlinux/extlinux.conf`。两份原文件保留一代 `.eaidk-backup` 备份，生成或基本检查失败时自动还原。重启后检查 `CmaTotal`。显示、摄像头、解码等功能仍需实板验证。

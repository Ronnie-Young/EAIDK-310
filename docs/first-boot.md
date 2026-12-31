# EAIDK-310 首次启动

无屏使用推荐 **Lite + 有线 SSH**。请先核对发布说明是否带有 **First login over wired SSH** 登录表。第 2、3 版请看[旧镜像说明](#第-23-版旧镜像)。原厂系统和其他项目的镜像有各自的启动方式与账号。

## 校验与写卡

1. 在同一次 [Release](https://github.com/Ronnie-Young/EAIDK-310/releases) 按发行版和 `lite` / `desktop` 选一份 `.img.xz` 或 `.img.gz`，下载该镜像与 `SHA256SUMS`。每次使用独立目录。
2. 进入该目录。如果只下载了镜像，在 macOS 上运行第一条命令，在 Linux 上运行第二条。应看到镜像校验通过。

   ```bash
   grep -F "  $(basename eaidk-310-*.img.*)" SHA256SUMS | shasum -a 256 -c -
   sha256sum -c SHA256SUMS --ignore-missing
   ```

3. 用支持相应压缩格式的镜像写卡工具写入一张空闲的 microSD。也可以先解压再写入整张卡。**写卡会清空选中的设备。** 请按容量和设备名称核对。先从卡启动验证，之后可按需[安装到 eMMC](emmc.md)。

## 开机与登录

**首次使用请接入只有你能访问的隔离网络。** 初始密码公开，能连接到设备的其他人也可以先登录改密。改密前不要开放公网访问、设置端口转发或接入多人共用的网络。

1. 断电插入写好的 TF 卡，接好 RJ45 网线，使用 5 V Micro-USB 供电。无屏首次使用无需 HDMI、键鼠、串口或额外配置文件。
2. **eMMC 仍有原厂引导时**，按住靠近 USB 接口的 **MASKROM**，按下并松开 **RESET**，再松开 **MASKROM**。松开 RESET 时一定要继续按住 MASKROM。不要按 RECOVER。有串口时可等出现文字后再松开 MASKROM。此操作保留 eMMC 的内容。使用原厂引导期间，每次重新启动都可能要重复。详见[实测按键顺序](../hardware/device-ref/rk3328/eaidk-310/hardware-reference.md#starting-from-a-card-with-the-emmc-in-place)。
3. **已把本项目引导装到 eMMC 时**，默认自动尝试 TF 卡，再尝试 eMMC。保持 `auto` 即可[插卡更新、拔卡启动 eMMC](emmc.md#以后用-tf-卡更新系统)。若曾设置 eMMC 优先，可在当前系统中用 [`sudo set-boot auto`](emmc.md#启动顺序) 恢复。若已启动某个内核，网络或登录失败不会自动切换系统。
4. 等待首次扩容和 SSH 主机密钥生成。当前源码构建的镜像用 Avahi 在局域网发布主机名。支持 mDNS 的电脑可将下表中的 `IP` 换成 `eaidk-310.local`，或在路由器的有线设备和 DHCP 租约中找板子。使用多块同名板时可在各自首次开机前给 `B2D-SEED` 的 `seed.txt` 添加不同的 `hostname=`，例如 `hostname=eaidk-lab-1`。地址随之变为 `eaidk-lab-1.local`。

### SSH 登录与首次改密

| 新镜像 | 用户名 | 初始密码 | 连接命令，将 IP 替换为板子地址 |
| --- | --- | --- | --- |
| Ubuntu 26.04 LTS Lite / Desktop | `ubuntu` | `ubuntu` | `ssh -t ubuntu@IP` |
| Debian 13 Lite / Desktop | `debian` | `debian` | `ssh -t debian@IP` |

在电脑终端连接已确认是自己板子的地址。首次登录需要交互式终端，先完成下面的步骤，再用 SFTP、IDE 或非交互命令。

1. SSH 提示输入密码时，输入初始密码。终端不回显密码字符。
2. 看到 `Current password:` 或旧密码提示时，再输入一次初始密码。
3. 在 `New password:` 和 `Retype new password:` 分别输入同一个新的强密码。不要在其他设备复用。
4. 改密后 SSH 可能断开。用同一命令和新密码重连。`sudo` 使用新密码。镜像禁止 SSH 空密码和 root 直接登录。

四版使用[共用的过期策略](../board/base.toml)和各发行版的公开初始口令配置（[Ubuntu](../ubuntu/26.04/base.toml)、[Debian](../debian/13/base.toml)）。镜像制作时就标记密码已过期，系统不会在下次启动时重新写入初始密码。只在首次登录时修改一次。按[迁移方式](emmc.md)复制已有系统会保留你设置的密码。

### Desktop 图形登录

开机直接显示 LightDM 登录界面。选择或输入上表的用户名，使用初始密码登录。按图形界面的提示输入当前密码和两次新密码，必要时用新密码重新登录并选择 Xfce。若已用 SSH 修改过，直接用新密码。两种入口使用同一账户，先在一边完成即可。Desktop 也可以全程通过 SSH 使用。

系统使用英文和 UTC。登录后用 `set-memory status` 查看状态，运行 `sudo set-memory` 打开[内存管理工具](memory-manager.md)。

## 核对镜像和运行中的系统

交互式 SSH 登录后，先看 `Image` 和 `Root` 两行。下面是输出示例。

~~~text
  Image    #5.1  |  Ubuntu 26.04 Lite  |  0123456789ab
  System   Ubuntu 26.04.1 LTS  |  Linux 7.4.0-4-arm64
  Root     eMMC /dev/mmcblk1p2  ext4  |  6.00 GiB free of 7.10 GiB
~~~

| 要核对的内容 | 在板上运行 |
| --- | --- |
| 镜像编号、构建时的发行版和桌面类型、内核选项、完整源码提交和构建链接 | `board-status --version` |
| 供脚本读取的镜像记录 | `cat /etc/eaidk-release` |
| 当前发行版和正在运行的内核 | `cat /etc/os-release` 和 `uname -r` |
| 当前根盘 | `board-status` 的 `Root` 行，或 `sudo set-boot status` 的 `Running from` |

编号使用 [GitHub Actions 的运行序号和尝试次数](https://docs.github.com/en/actions/reference/workflows-and-actions/variables)。`#5.1` 是第 5 次运行的第 1 次尝试，重跑生成的镜像为 `#5.2`。只重跑失败任务时，下载表里各镜像的尝试次数可能不同。请同时核对编号、Ubuntu 或 Debian、Lite 或 Desktop。镜像文件名保持兼容旧版 `install-system`，不同 Release 请分目录保存。

`IMAGE_VERSION` 随原始镜像保留。更新软件包、升级内核或把系统从 TF 迁到 eMMC 都不会改变它。旧镜像没有这项记录，复制新工具后会显示 `build number unavailable`。如果保留了原始压缩文件，可以对照对应 Release 的 `SHA256SUMS` 核验。仅凭发行版和内核版本无法确定构建编号。

## 无屏启动排查

这块板的[网口灯由 GPIO 控制](../hardware/device-ref/rk3328/eaidk-310/hardware-reference.md#ethernet)。当前源码用网卡的硬件路径选择板载接口，不依赖固定的 `eth0` 或 `end0` 名称。绿灯跟随链路，黄灯在收发时闪烁。灯熄灭时仍可查看路由器的 DHCP 租约。Ubuntu 的 [SSH 按需启动](https://discourse.ubuntu.com/t/sshd-now-uses-socket-based-activation-ubuntu-22-10-and-later/30189) 允许 `ssh.socket` 已启动、`ssh.service` 在首次连接前处于 inactive。无需手动改服务模式。

当前源码在交互式 SSH 成功登录后显示一次状态。运行 `board-status` 可刷新。远程单条命令、SFTP、非交互脚本和设置了 `~/.hushlogin` 的用户不会看到这段额外输出。状态只读取本机信息。检查网口时也可运行以下命令。

~~~bash
ip -br -4 address
ip route
systemctl is-active ssh.socket ssh.service avahi-daemon
ss -lnt 'sport = :22'
sudo journalctl -b -u eaidk-lan-leds.service --no-pager
~~~

同一局域网的地址发现依赖组播。若路由器过滤了 mDNS 或多台设备同名，可直接用 DHCP 分配的 IP。要保持地址固定，可在路由器按实际有线 MAC 地址配置 DHCP 保留。无需把局域网地址打包进通用镜像。

| 现象 | 排查顺序 |
| --- | --- |
| 路由器没有新 IP | DHCP 无需等待登录。先确认 TF 卡写入的是整盘镜像，按上述按键顺序重新启动。检查路由器端口链路灯，换网线或端口，确认有线网段开启 DHCP。主机名可能不显示，比较上电前后的租约。板上的红灯只说明供电。 |
| 已分配 IP，SSH 暂时连不上 | 确认地址属于这块板，等待首次扩容和密钥生成。确认电脑与板子可互访，访客网络可能把设备隔离。 |
| 可以连接，但未出现改密提示或认证失败 | 核对实际启动介质、镜像版本和用户名，使用 `ssh -t`。已改过密码的系统需使用新密码。若提示主机密钥变化，先核实设备身份及是否重刷。 |

仍无法判断实际启动位置时，可选用 **3.3 V TTL 串口**，UART2，1500000 波特，8N1，无流控，接法见[板卡资料](../hardware/)。`U-Boot SPL 2026.10` 表示本项目使用的引导版本，`U-Boot 2017.09` 通常是原厂引导。只凭没有 IP 无法区分引导、内核和网络故障。登录后用 `findmnt -no SOURCE /` 和 `lsblk -o NAME,SIZE,MODEL,MOUNTPOINTS` 核对实际根盘。

## 更新现有系统的工具

适用于已经能从 TF 或 eMMC 启动、正常登录 SSH 且具有本项目存储工具的镜像。下列命令只更新当前运行系统的工具和网络服务，不重新分区、不重写引导，也不会给旧系统补写新的镜像编号。要让以后插卡更新时自动优先 TF，请看[首次迁移到 eMMC](emmc.md#从-tf-卡迁到-emmc)。

先在有当前源码的电脑上，进入本仓库根目录。替换示例中的用户名和 IP。以下操作会在板子主目录新建一个传输目录，若已存在请换一个空目录。

~~~bash
board=ubuntu@192.0.2.10
(
  set -e
  cd board/devices/eaidk-310/overlay
  ssh "$board" 'mkdir -m 700 ~/eaidk-update'
  scp usr/local/bin/board-status usr/local/lib/eaidk-310/{lan-leds,storage.py} \
    etc/profile.d/40-eaidk-310.sh etc/systemd/system/eaidk-lan-leds.service \
    etc/udev/rules.d/85-eaidk-lan-leds.rules "${board}:eaidk-update/"
)
~~~

然后在板子的 SSH 窗口中执行。`install -b` 会为已有的同名文件留一份备份。这里不用重启整机，重新登录即可查看摘要。

~~~bash
(
  set -e
  cd ~/eaidk-update
  sudo install -b -m 755 board-status /usr/local/bin/
  sudo install -b -m 755 lan-leds /usr/local/lib/eaidk-310/
  sudo install -b -m 644 storage.py /usr/local/lib/eaidk-310/
  sudo install -b -m 644 40-eaidk-310.sh /etc/profile.d/
  sudo install -b -m 644 eaidk-lan-leds.service /etc/systemd/system/
  sudo install -b -m 644 85-eaidk-lan-leds.rules /etc/udev/rules.d/
  sudo systemctl daemon-reload
  sudo udevadm control --reload-rules
  sudo systemctl start eaidk-lan-leds.service
  board-status
  sudo set-boot status
)
~~~

若希望通过 `.local` 名字找到板子，可安装并启用 [Avahi](https://manpages.debian.org/trixie/avahi-daemon/avahi-daemon.conf.5.en.html)。需要能访问发行版软件源。

~~~bash
sudo apt-get update && sudo apt-get install --no-install-recommends avahi-daemon
sudo systemctl enable --now avahi-daemon.service
~~~

Ubuntu 26.04 使用 [sudo-rs](https://ubuntu.com/os/docs/latest/how-to/security/user-management/) 时，提示符和星号反馈可能与传统实现不同。新镜像在构建时选择经典 sudo，明确关闭 `pwfeedback`，用户仍需输入自己的密码。已有 Ubuntu 系统可用下列命令选择已安装的传统实现并验证。Debian 无需切换。保留当前 SSH 会话，另开终端确认管理命令可用。

~~~bash
sudo update-alternatives --set sudo /usr/bin/sudo.ws
sudo -k
sudo -v
~~~

## 第 2、3 版旧镜像

[第 2 版](https://github.com/Ronnie-Young/EAIDK-310/actions/runs/52680974080)和[第 3 版](https://github.com/Ronnie-Young/EAIDK-310/actions/runs/52719047953)账号仍为 `ubuntu` 或 `debian`。初始密码为构建时生成的随机值，未随 Release 分发。旧版需在 HDMI 键盘或串口控制台按回车设置自己的密码，再使用 SSH。已经设过密码的旧系统继续用原密码。

旧镜像单独添加 SSH 公钥也不会解除首次密码过期要求，见[构建器说明](https://github.com/gregordinary/boot2deb/blob/5adf3a18fca019251e6ed19de39f21b66c5ba7d0/docs/src/access.md#keys-and-password-expiry)。无屏新装请选带登录表的新 Release，先备份再重写 TF 卡，或另用一张空卡。无需改动原厂 eMMC。

## 自动扩容

当前工作流用 [boot2deb 的内容自适应模式](https://github.com/gregordinary/boot2deb/blob/5adf3a18fca019251e6ed19de39f21b66c5ba7d0/docs/src/reference/config-model.md#image-size)生成整盘镜像。每份镜像容纳自己的系统文件、文件系统元数据、引导区和分区表，ext4 另留约 5% 的写入空间，供首启生成 SSH 密钥、日志等。选择介质时看解压后的容量。

[首次启动服务](https://github.com/gregordinary/boot2deb/blob/5adf3a18fca019251e6ed19de39f21b66c5ba7d0/base/overlay/usr/lib/boot2deb/first-boot)识别实际挂载 `/` 的磁盘，用 `sfdisk` 扩大根分区，`partx` 更新内核看到的大小，最后用 `resize2fs` 在线扩展 ext4。只扩展当前根盘。TF 卡启动时不会借用 eMMC。正常完成后写入 `/var/lib/boot2deb/first-boot.done`，中途失败会在下次启动重试。

- 直接写入 Release 的布局把 `/boot` 放在根文件系统内，U-Boot 位于前面的引导区。要单独分区，可在另一块介质上用 [安装工具](emmc.md#容量与分区) 重新规划。
- `/tmp` 不单独划磁盘分区，实际挂载方式用 `findmnt -T /tmp` 确认。
- 原始镜像默认使用 ZRAM。选择磁盘交换时由 [set-memory](memory-manager.md) 在根文件系统内创建文件，无需预留 Swap 分区。实验性方案 C 另需专用空白分区，扩容过程不会替它分区。

登录后执行以下只读检查。若 `df` 显示的容量仍接近最初的镜像大小，请先检查日志。

```bash
findmnt -no SOURCE,FSTYPE /
lsblk -o NAME,SIZE,TYPE,FSTYPE,MOUNTPOINTS
df -h /
sudo journalctl -b -u boot2deb-firstboot.service --no-pager
```

## 实板检查

```bash
if command -v board-status >/dev/null; then board-status --version; fi
cat /etc/os-release
uname -r
tr -d '\000' </proc/device-tree/model
findmnt /
lsblk -o NAME,SIZE,FSTYPE,MOUNTPOINTS
ip -br address
sudo boot2deb-selftest
```

核对发行版、内核、板名、根文件系统所在卡和有线网络地址。若有错误，记录镜像名、Release 标签和串口日志，提交问题前去掉密码、私钥、识别码和网络信息。

如果没有写过 eMMC，正常关机、断电拔出卡再开机，即可回到原系统。覆盖原系统前请先阅读 [eMMC 安装与启动策略](emmc.md)。AP6255 需要匹配固件和校准数据，当前镜像优先测试有线网。

[上游的启动记录](https://github.com/gregordinary/boot2deb/blob/5adf3a18fca019251e6ed19de39f21b66c5ba7d0/docs/src/boards/eaidk-310.md) · [板级实测和限制](../hardware/device-ref/rk3328/eaidk-310/hardware-reference.md)

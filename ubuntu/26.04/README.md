# Ubuntu 26.04 LTS · Resolute

[手动构建全部四版](https://github.com/Ronnie-Young/EAIDK-310/actions/workflows/images.yml) · [配方](recipes/eaidk-310/resolute.toml) · [来源锁](recipes/eaidk-310/resolute.lock)

目标是 EAIDK-310 的 ARM64 最小服务器系统。使用 Ubuntu 的 `resolute`、更新、安全及 backports 软件源，采用 netplan、systemd-networkd、chrony 和 dracut。版本以当次软件包清单为准。发行版的 LTS 支持周期不包含本项目自行构建的主线内核和引导程序。

[Lite](../../profiles/lite/) 保持纯命令行。[Desktop](../../profiles/desktop/) 加入 Xfce、X11、LightDM 和 GNOME Web。两个版本均使用英文和 UTC。

默认选择 Linux 7.4 和 U-Boot 2026.10，沿用 [EAIDK-310 的硬件配置](../../board/devices/eaidk-310.toml)。新镜像使用 `ubuntu` / `ubuntu` 首次登录，强制改密。请在可信隔离网络用 `ssh -t ubuntu@IP`，Desktop 也可在 LightDM 图形界面完成。第 2、3 版不适用。详见[启动说明](../../docs/first-boot.md)。

[Ubuntu 官方发行信息](https://releases.ubuntu.com/26.04/) · [构建器的 Ubuntu 设置](https://github.com/gregordinary/boot2deb/blob/5adf3a18fca019251e6ed19de39f21b66c5ba7d0/distros/ubuntu.toml)

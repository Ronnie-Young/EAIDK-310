# Debian 13 · Trixie

[手动构建全部四版](https://github.com/Ronnie-Young/EAIDK-310/actions/workflows/images.yml) · [配方](recipes/eaidk-310/trixie.toml) · [来源锁](recipes/eaidk-310/trixie.lock)

目标为当前稳定系列 Debian 13 ARM64，使用 `trixie` 及对应的更新与安全软件源。发行版小版本随软件源更新。采用有线 DHCP、systemd-timesyncd 和 initramfs-tools。上游板卡示例的 Forky 属于 testing，本项目单独提供 Trixie 配方。

[Lite](../../profiles/lite/) 保持纯命令行。[Desktop](../../profiles/desktop/) 加入 Xfce、X11、LightDM 和 GNOME Web。两个版本均使用英文和 UTC。

默认选择 Linux 7.4 和 U-Boot 2026.10，沿用 [EAIDK-310 的硬件配置](../../board/devices/eaidk-310.toml)。首次在本地控制台为 `debian` 设置密码。具体步骤见[启动说明](../../docs/first-boot.md)。

[Debian 官方发行信息](https://www.debian.org/releases/trixie/) · [构建器的 Debian 设置](https://github.com/gregordinary/boot2deb/blob/5adf3a18fca019251e6ed19de39f21b66c5ba7d0/distros/debian.toml)

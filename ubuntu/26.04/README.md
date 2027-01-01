# Ubuntu 26.04 LTS · Resolute

[手动构建全部四版](https://github.com/Ronnie-Young/EAIDK-310/actions/workflows/images.yml) · [配方](recipes/eaidk-310/resolute.toml) · [来源锁](recipes/eaidk-310/resolute.lock)

目标是 EAIDK-310 的 ARM64 最小服务器系统。使用 Ubuntu 的 `resolute`、更新、安全及 backports 软件源，采用 netplan、systemd-networkd、chrony 和 dracut。版本以当次软件包清单为准。发行版的 LTS 支持周期不包含本项目自行构建的主线内核和引导程序。

[Lite](../../profiles/lite/) 保持纯命令行。[Desktop](../../profiles/desktop/) 加入 Xfce、X11、LightDM 和 GNOME Web。两个版本均使用英文和 UTC。

默认选择 Linux 7.4 和 U-Boot 2026.10，沿用 [EAIDK-310 的硬件配置](../../board/devices/eaidk-310.toml)。新镜像使用 `ubuntu` / `ubuntu` 首次登录，强制改密。请在可信隔离网络用 `ssh -t ubuntu@IP`，Desktop 也可在 LightDM 图形界面完成。第 2、3 版不适用。详见[启动说明](../../docs/first-boot.md)。

## 开机与校时

Lite 和 Desktop 都在后台运行 chrony。[启动配置](devices/eaidk-310/overlay/etc/systemd/system/chrony-wait.service.d/90-eaidk-310.conf)让 `multi-user.target` 无需等待网络校时。依赖 `time-sync.target` 的定时任务仍沿用构建器约 45 秒的等待上限。离线时也能完成启动，联网后 chrony 会继续校时。

板子断电后可能丢失日期。[保存时间的服务](devices/eaidk-310/overlay/etc/systemd/system/eaidk-save-clock.service)在这轮等待结束后检查一次同步状态。已同步时更新 `/var/lib/systemd/timesync/clock` 的修改时间，供 [systemd 下次启动时作为时间下限](https://www.freedesktop.org/software/systemd/man/latest/systemd.html#System%20clock%20epoch)。未同步时保留原值。首次刷入或断电很久后，仍可能短暂出现证书尚未生效的提示。运行 `chronyc -n tracking` 可查看同步情况。

用 `systemd-analyze critical-chain multi-user.target` 检查登录目标的依赖路径。后台校时仍会出现在 `systemd-analyze blame` 中，启动总耗时也可能包含它。有线 SSH 还需要网口取得地址并开始监听。

[Ubuntu 官方发行信息](https://releases.ubuntu.com/26.04/) · [构建器的 Ubuntu 设置](https://github.com/gregordinary/boot2deb/blob/5adf3a18fca019251e6ed19de39f21b66c5ba7d0/distros/ubuntu.toml)

# 来源与许可范围

仓库根目录的 [MITNC-1.0](LICENSE) 适用于本项目原创部分。文本采用 [The Shop 归档的 MIT + NO CLAUDE 1.0](https://github.com/the-shop/mitnc/blob/main/versions/MITNC-1.0/LICENSE)，填写了仓库所有者。下列第三方文件、配置派生部分和镜像内的软件保留其原有许可与标识。

| 范围 | 上游与说明 |
| --- | --- |
| `output/pdf/` | OPEN AI LAB 公开教程及板级原理图，来自[资料存档](https://files.kos.org.cn/rockchip/eaidk310/)，保留原文，版权归原权利人。逐份网址见[资料索引](EAIDK-310资料索引.md) |
| `hardware/device-ref/` | gregordinary 的 [device-ref · cb45763](https://github.com/gregordinary/device-ref/tree/cb45763ded7006443ba751f503818d8ea7192e42/rk3328)，按 [CC BY 4.0](hardware/device-ref/LICENSE) 收录部分原始文档 |
| `hardware/linux/`、`hardware/boot2deb-board.md`、派生的版本锁 | gregordinary 的 [boot2deb · 5adf3a1](https://github.com/gregordinary/boot2deb/tree/5adf3a18fca019251e6ed19de39f21b66c5ba7d0)，保留[许可文本](hardware/LICENSES/boot2deb-GPL-3.0.txt)。Linux 板级 DTS 文件头提供 GPL-2.0+ 或 MIT 选择。锁基于上游 forky.lock，调整了发行版与说明 |
| `hardware/patches/` 和 `hardware/u-boot/` | gregordinary 的 [patches · d916be8](https://github.com/gregordinary/patches/tree/d916be88f42f7c2e1fd1ce577c9257101a95072b/rk3328)。板级 U-Boot 文件由该补丁展开，保留原标识。按上游说明，内核补丁为 GPL-2.0-only，引导器补丁为 GPL-2.0-or-later，序列元数据见文件头。[GPLv2](hardware/LICENSES/GPL-2.0.txt) · [GPLv3](hardware/patches/LICENSES/GPL-3.0-or-later.txt) |

[boot2deb 编译环境补丁](ci/boot2deb-shared-host.patch)是对上游构建器的修改，采用其 GPL-3.0-or-later 许可，仅在云端构建工作区应用。来源记录中的构建器因此可能显示 `dirty = true`。仓库保留原始提交号和完整补丁，便于追溯。

第三方文档按目录选取，原文中指向其他板型或完整手册的相对链接可在上游仓库查看。未将本项目的许可附加到第三方组件上。

## 镜像内容

本项目另提供 [Linux CPU 型号补丁](hardware/linux/101-eaidk-310-cpu-name.patch)（GPL-2.0-only）和 [U-Boot 启动顺序补丁](hardware/u-boot/0002-eaidk-310-boot-order.patch)（GPL-2.0-or-later）。[云端脚本](ci/board-patches.py)在核验原始序列后追加两份补丁，更新对应摘要和包修订号。可选的[内核配置片段](board/fragments/device/eaidk-310.config)也纳入构建器配置摘要。

新构建的实际版本锁、软件包计划和来源记录在对应 Actions Run 的 `verified-*` 产物内保留 5 天。Release 提供四份镜像、校验表和对应源码提交链接。Linux 内核、U-Boot、BL31 和用户空间分别使用各自的许可证。查看上游源码及分发条款时，请以具体版本锁为准。

- [Linux 7.4 源码](https://github.com/torvalds/linux/tree/87b69755cfd30f028f8f8822a7f1ea88036f7d88) 和 [Linux stable 补丁版本](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/)
- [U-Boot 2026.10](https://github.com/u-boot/u-boot/tree/5508406582f6f7120dce0c4b3059819a41788db2) 和 [Rockchip rkbin](https://github.com/rockchip-linux/rkbin/tree/3e288fe814e059dd06833495f845cab04ac20a5c)
- [Debian Sources](https://sources.debian.org/) 和 [Ubuntu 源码包](https://launchpad.net/ubuntu/+sources)。镜像内各软件包的许可说明一般位于 `/usr/share/doc/<包名>/copyright`。

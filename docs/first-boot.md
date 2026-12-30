# EAIDK-310 首次启动

以下步骤适用于这个仓库生成的镜像。其他项目、原厂恢复包使用的引导和分区方式可能不同。

## 校验与写卡

1. 在同一次 [Release](https://github.com/Ronnie-Young/EAIDK-310/releases) 按发行版和 `lite` / `desktop` 选一份 `.img.xz` 或 `.img.gz`，下载该镜像与 `SHA256SUMS`。每次使用独立目录。
2. 进入该目录。如果只下载了镜像，在 macOS 上运行第一条命令，在 Linux 上运行第二条。应看到镜像校验通过。

   ```bash
   grep -F "  $(basename eaidk-310-*.img.*)" SHA256SUMS | shasum -a 256 -c -
   sha256sum -c SHA256SUMS --ignore-missing
   ```

3. 用支持相应压缩格式的镜像写卡工具写入一张空闲的 microSD。也可以先解压再写入整张卡。**写卡会清空选中的设备。** 请按容量和设备名称核对，保留原厂 eMMC，不在板上执行安装命令。

## 开机与登录

- 推荐接有线网络，使用 5 V Micro-USB 供电。可接 HDMI 和 USB 键盘，也可使用 **3.3 V TTL 串口**，UART2，1500000 波特，8N1，无流控。CON2 针脚图及接法见[板卡资料](../hardware/)。
- 断电插卡。若 eMMC 仍是原厂引导，按住 **MASKROM**，上电后按下并松开 **RESET**，看到串口文字后松开 MASKROM。保留原厂引导时，每次启动这张卡可能都需要这样操作。不要误按 RECOVER。
- 看到 `U-Boot SPL 2026.10` 表示进入了这套引导。看到 `U-Boot 2017.09` 通常表示仍在运行原厂引导。不同批次的出厂内容可能不同。
- 系统首次扩容后，在本地串口或 HDMI 控制台看到提示时按回车，按两次提示自行输入新密码。两路控制台共享首次设置状态。在自己的可信环境中完成，避免他人抢先接触设备。Ubuntu 账户是 `ubuntu`，Debian 是 `debian`。启动后再验证 SSH。**没有公开默认密码。**
- 构建器生成的随机密码文件留在临时运行器。镜像首次启动时的 [控制台设置程序](../board/devices/eaidk-310/overlay/usr/local/lib/eaidk-310/enroll.sh) 用系统的 `passwd` 设置本机密码。若未看到提示，先检查串口输出、HDMI 和键盘，保留启动日志供排查。
- Desktop 首次设置完密码后进入 LightDM，选择 Xfce 会话并登录。Lite 保持命令行。系统语言为英文，时区为 UTC。

## 实板检查

```bash
cat /etc/os-release
uname -r
tr -d '\000' </proc/device-tree/model
findmnt /
lsblk -o NAME,SIZE,FSTYPE,MOUNTPOINTS
ip -br address
sudo boot2deb-selftest
```

核对发行版、内核、板名、根文件系统所在卡和有线网络地址。若有错误，记录镜像名、Release 标签和串口日志，提交问题前去掉密码、私钥、识别码和网络信息。

如要回到 eMMC 中的原系统，正常关机，断电拔出卡，再开机。后续打算写入 eMMC 时，先完成并验证整盘备份。AP6255 需要匹配固件和校准数据，当前镜像优先测试有线网。

[上游的启动记录](https://github.com/gregordinary/boot2deb/blob/5adf3a18fca019251e6ed19de39f21b66c5ba7d0/docs/src/boards/eaidk-310.md) · [板级实测和限制](../hardware/device-ref/rk3328/eaidk-310/hardware-reference.md)

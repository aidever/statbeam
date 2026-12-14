# Statbeam 维护指南

## 查看状态

```sh
sudo systemctl status statbeam-collector statbeam-web nginx --no-pager
sudo journalctl -u statbeam-collector -u statbeam-web --since today
sudo systemctl list-timers certbot.timer
```

采集器每 5 秒读取一次系统计数器。首次启动需要两个读数才能计算速率。若页面显示「采集延迟」，请先检查采集器日志和磁盘剩余空间。网页只读接口使用 Unix 套接字 `/run/statbeam-api/statbeam.sock`，Nginx 进程需要属于 `www-data` 组。

## 设备选择

默认选择 IPv4 默认路由中优先级最高的网卡，以及根分区所在的块设备。根文件系统位于 LVM、容器或特殊存储上时，自动检测结果可能与期望监控的物理盘不同。每个实例统计一张网卡和一个块设备。

```sh
ls /sys/class/net /sys/class/block
sudo systemctl edit statbeam-collector
```

按需写入下面的任一设置。使用设备名，省略 `/dev/` 前缀。

```ini
[Service]
Environment=STATBEAM_INTERFACE=eth0
Environment=STATBEAM_DRIVE=nvme0n1
```

保存后运行 `sudo systemctl restart statbeam-collector`。磁盘容量始终按根分区计算，驱动器设置只影响读写速率。网卡累计量跟随内核计数器，重启或重置接口后会重新计数。

## 密钥管理

首次安装生成 192 位随机密钥。只有 root 能直接读取明文，Web 服务通过 systemd 凭据读取 SHA-256 校验值。请勿把密钥或校验文件放入网站目录、版本库或公开工单。

查看当前密钥可执行 `sudo cat /etc/statbeam/access.key`。如果密钥泄露，在受信任的终端执行以下命令。更换密钥会重启 Web 服务并注销所有会话，采集器继续运行。

```sh
sudo python3 -I /opt/statbeam/rotate.py
sudo cat /etc/statbeam/access.key
```

默认 HTTPS 站点使用 443 端口，登录接口会检查请求来源。反向代理应保留原始主机名。登录失败次数过多时 Nginx 会返回 429，请稍后重试。

## 备份和升级

`/var/lib/statbeam/metrics.sqlite3` 使用 WAL 模式。可以用 SQLite 在线备份，避免在运行中只复制主数据库文件而漏掉尚未合并的记录。下面的命令使用 Debian 的 `sqlite3` 包，在 root 家目录创建带时间戳的备份。

```sh
sudo apt-get install -y sqlite3
sudo sh -c 'umask 077; sqlite3 /var/lib/statbeam/metrics.sqlite3 ".backup /root/statbeam-$(date +%Y%m%d-%H%M%S).sqlite3"'
```

升级前检查拉取的变更。在仓库根目录执行 `git pull --ff-only`，再运行 `sudo ./deploy/install.sh`。安装脚本保留已有密钥和数据库，重启两个服务。网站配置需自行合并。请将 `/etc/statbeam/` 的备份单独加密保存。

## 证书续期

按 [README](../README.md) 安装时，Debian 的 `certbot.timer` 会管理续期。可运行 `sudo certbot renew --cert-name statbeam --dry-run` 检查域名验证。HTTP 入口需保留 `/.well-known/acme-challenge/` 路径。

仓库另外提供了[续期服务](../deploy/statbeam-renew.service)和[定时器](../deploy/statbeam-renew.timer)，适用于在 `/opt/statbeam-certbot/` 使用独立 Certbot 环境、需要每六小时检查短期证书的部署。这两个文件默认不会安装。若使用自定义定时器，请确保同一证书只有一个续期任务。

## 指标口径

- CPU 使用率排除空闲和 I/O 等待。负载是 1、5、15 分钟的移动平均值。
- 已用内存等于总量减去 `MemAvailable`。根分区占用率等于已用量除以总量，系统保留空间单独列出。
- 网络和磁盘读写的峰值取同一采样时刻双向速率之和的最大值。速率按字节每秒显示，1 KiB 等于 1,024 字节。
- `samples` 保存 5 秒记录，`minutes` 保存每分钟的样本数、累加值和峰值。页面只展示已有历史，CSV 记录每个图表区间的 UTC 起点和样本数。

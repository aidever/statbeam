<p align="center">
  <img src="web/mark.svg" width="56" alt="">
</p>
<h1 align="center">Statbeam</h1>
<p align="center">
  一把查看密钥，随时看清 Linux 主机过去 30 天的负载。<br>
  A self-hosted Linux dashboard with local SQLite history and a single viewing key.
</p>
<p align="center">
  <a href="#部署">部署</a> · <a href="#手机查看">手机查看</a> · <a href="docs/login.webp">登录页</a> · <a href="docs/operations.md">维护指南</a>
</p>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/desktop-dark.webp">
  <img alt="Statbeam 桌面面板，展示四项资源、趋势、主机信息和逐核负载" src="docs/desktop.webp">
</picture>

Statbeam 每 5 秒读取一次 Linux 系统计数器，把记录保存在本机 SQLite 数据库。关闭网页后，采集仍会继续。网页提供只读访问，字体、图标和脚本全部由本机提供。

| 指标 | 可以查看 |
| --- | --- |
| CPU | 总使用率、逐核热力图、1 / 5 / 15 分钟负载 |
| 内存 | 已用、可用、总量和交换空间 |
| 磁盘 | 根分区容量、系统保留空间、块设备读写速率 |
| 网络 | 默认网卡的收发速率与累计流量 |

选择资源卡片，在 15 分钟、1 小时、6 小时、24 小时、7 天和 30 天之间切换。长时段按样本数加权计算均值，峰值来自 5 秒原始记录。图表使用浏览器本地时间，导出的 CSV 使用 UTC。

## 手机查看

轻点主机名查看配置。手指在曲线上横向滑动可逐点读数，纵向滑动可滚动页面。放大图表后可横屏切换时段。导出、指标说明和退出都在右上角的更多菜单中。

![手机上的密钥登录、明亮模式 CPU 趋势和深色模式网络趋势](docs/mobile.webp)

所有截图均使用模拟数据。可分别查看[浅色桌面版](docs/desktop.webp)和[深色桌面版](docs/desktop-dark.webp)。

## 部署

以下示例适用于使用 systemd、Nginx 和独立域名的 **Debian 13** 主机。将域名的 A 记录指向主机，确保 TCP 80 和 443 可达。示例站点监听 IPv4。请先阅读[安装脚本](deploy/install.sh)，已有 HTTPS 入口时可复用证书并参考[站点模板](deploy/statbeam.nginx)。

### 1. 启动采集和只读接口

```sh
sudo apt-get update
sudo apt-get install -y git python3 gunicorn nginx certbot
git clone https://github.com/aidever/statbeam.git
cd statbeam
sudo ./deploy/install.sh
sudo systemctl is-active statbeam-collector statbeam-web
```

安装脚本创建专用用户、生成随机密钥并启动两个服务。首次采样约需 5 秒。数据库由 systemd 管理，接口只监听 Unix 套接字。脚本保留已有数据和密钥，Nginx 站点由下面的步骤单独配置。

### 2. 配置 HTTPS

将第一行换成自己的域名。下面的命令适用于还没有同名站点的新安装，先启用 HTTP 验证路径申请证书，再启用完整的 HTTPS 站点。

```sh
domain=monitor.example.com
sudo install -d -m 0755 /var/www/statbeam-acme
sed "s/monitor\.example\.com/$domain/g" deploy/statbeam.nginx |
  sed '/^# HTTPS/,$d' |
  sudo tee /etc/nginx/sites-available/statbeam >/dev/null
sudo ln -s /etc/nginx/sites-available/statbeam /etc/nginx/sites-enabled/statbeam
sudo nginx -t && sudo systemctl reload nginx

sudo certbot certonly --webroot -w /var/www/statbeam-acme --cert-name statbeam -d "$domain"
```

证书签发成功后，在同一终端执行下列命令。续期由 Debian 的 Certbot 定时器负责。

```sh
sed "s/monitor\.example\.com/$domain/g" deploy/statbeam.nginx |
  sudo tee /etc/nginx/sites-available/statbeam >/dev/null
sudo nginx -t && sudo systemctl reload nginx
printf '%s\n' '#!/bin/sh' 'systemctl reload nginx' |
  sudo tee /etc/letsencrypt/renewal-hooks/deploy/statbeam-reload >/dev/null
sudo chmod 0755 /etc/letsencrypt/renewal-hooks/deploy/statbeam-reload
sudo systemctl enable --now certbot.timer
sudo cat /etc/statbeam/access.key
```

打开 `https://你的域名/`，输入上一步显示的密钥。请在私人终端查看和保管密钥，避免将它写入网址或截图。登录会话最长保留 7 天，退出或重启 Web 服务后失效。

如果采集器没有找到默认网卡或根磁盘，参见[设备选择和故障排查](docs/operations.md)。单机部署使用一个 Gunicorn worker，会话保存在该进程内存中。

## 开发

- [sampler.py](sampler.py) 从 `/proc`、`/sys` 和根文件系统读取指标。
- [collector.py](collector.py) 写入原始记录和每分钟汇总，每小时清理约 30 天前的数据。
- [server.py](server.py) 验证密钥和会话，以只读方式查询 SQLite。
- [web/](web/) 使用原生 JavaScript、CSS 和 SVG，无需前端构建步骤。
- [art/device.py](art/device.py) 是服务器插图的 Blender 源文件。字体及图标的第三方许可见 [web/licenses.txt](web/licenses.txt)。

在 Python 3.11 或更高版本下运行 `python3 -m unittest -v`。测试使用内存数据库和临时凭据。

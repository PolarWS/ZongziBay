# ZongziBay 使用教程

## 准备工作

- 一台装了 Docker 的 NAS 或服务器。
- 已运行的 qBittorrent、Transmission 或 Aria2。准备好粽子湾可访问的地址，以及下载器需要的账号、密码或 RPC 密钥。
- 宿主机上的下载目录和媒体归档目录。TMDB 和 Assrt 的配置可在向导里完成，也可以填入自己的密钥。[API Key 获取指南](api_keys_guide.md)

## 启动容器

以下以 `/srv/downloads` 和 `/srv/media` 为例，按你的目录修改 `-v` 左侧的路径。

```bash
docker run -d \
  --name zongzibay \
  --restart unless-stopped \
  -p 8000:8000 \
  -v /srv/zongzibay/config:/app/config \
  -v /srv/downloads:/downloads \
  -v /srv/media:/media \
  polarws/zongzibay:latest
```

| 容器内路径 | 用途 |
| --- | --- |
| `/app/config` | 保存配置与 SQLite 数据库 |
| `/downloads` | 下载器保存文件的位置 |
| `/media` | 电影、剧集和番剧的归档位置 |

如果下载器也在容器中，让它把同一个宿主机下载目录挂到 `/downloads`。使用下载器移动归档时，也把归档目录挂到下载器的 `/media`，并确保有写权限。如果需要排查启动或下载问题，可以运行 `docker logs zongzibay`，或在容器启动参数中添加 `-e ZONGZIBAY_LOG_LEVEL=DEBUG`。

## 首次配置

1. 打开 `http://服务器地址:8000`，进入初始化向导并创建管理员。
2. 选择下载器，填写连接信息并测试。使用 Docker 时，地址应从粽子湾容器内可访问，例如两个容器在同一 Docker 网络上时可使用下载器的服务名。
3. 配置 TMDB 和 Assrt。TMDB 用于影片元数据，Assrt 用于字幕。
4. 填写下载和归档目录。按上面的挂载示例，可以用 `/downloads` 作为默认下载目录，再用 `/media/电影`、`/media/剧集` 和 `/media/番剧` 分别归档。
5. 在「连通性」页点击「开始测试」，完成后登录。

<a href="image/setting_3.png"><img src="image/setting_3.png" width="740" alt="初始化目录步骤全页，包含根路径、下载路径、归档路径和步骤导航"></a>

[查看登录页](image/login.png)

## 搜索资源和创建任务

可以在首页从片名开始搜索，也可以在资源详情里打开磁链解析。首页任务列表会显示下载、做种、完成与文件失败等状态。

[查看首页](image/ZongziBay_home.png) · [搜索结果](image/resource_search.png) · [资源详情](image/resource_detail.png)

1. 解析完成后，勾选要下载的文件。使用树形视图可以按文件夹全选，文件夹上的减号代表只选中了部分文件。
2. 点击「智能重命名」预览归档名称。单个文件可手动改名，也可用「撤销」恢复。
3. 确认任务类型、下载路径和归档路径，再点击「创建任务」。

[![磁链解析全页，包含资源信息、文件列表、任务设置和创建任务](image/magnet_files.png)](image/magnet_files.png)

[树形视图全页](image/magnet_tree.png) · [手机磁链解析全页](image/magnet_mobile.png)

qBittorrent 和 Transmission 支持通过下载器重命名与移动归档。Aria2 使用复制归档，下载目录与归档目录会分别占用磁盘空间。

## 修改设置

点击首页右上角的齿轮，进入设置后可以切换下载器，以及调整服务、路径和重命名模板。[查看设置入口](image/setting_1.png)

<a href="image/settings_downloader.png"><img src="image/settings_downloader.png" width="740" alt="下载器设置全页，包含设置导航、下载器选择、连接参数和保存操作"></a>

界面截图使用示例数据。

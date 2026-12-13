<p align="center">
  <img src="docs/image/zongzibay_logo.svg" alt="ZongziBay" width="64">
</p>

<h1 align="center">ZongziBay 粽子湾</h1>

<p align="center">
  在 NAS 上搜索片源、管理下载，把文件整理到自己的媒体目录。
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-64d86d?style=flat-square&amp;labelColor=24292f" alt="MIT 许可证"></a>
  <a href="https://hub.docker.com/r/polarws/zongzibay"><img src="https://img.shields.io/docker/pulls/polarws/zongzibay?style=flat-square&amp;logo=docker&amp;logoColor=white&amp;label=Docker%20Hub&amp;labelColor=24292f&amp;color=64d86d" alt="Docker Hub 拉取量"></a>
  <img src="https://img.shields.io/badge/Python-3.11%2B-64d86d?style=flat-square&amp;logo=python&amp;logoColor=white&amp;labelColor=24292f" alt="Python 3.11+">
  <img src="https://img.shields.io/badge/Nuxt-4-64d86d?style=flat-square&amp;logo=nuxt&amp;logoColor=white&amp;labelColor=24292f" alt="Nuxt 4">
</p>

<p align="center">
  <a href="#docker-部署">Docker 部署</a> ·
  <a href="docs/usage_guide.md">使用教程</a> ·
  <a href="https://blog.polarws.moe/articlePage/21">飞牛 OS 图文部署</a> ·
  <a href="https://github.com/PolarWS/ZongziBay/releases">版本发布</a>
</p>

粽子湾连接你已经在用的下载器。以一季剧集为例，你可以在网页里找到片源或粘贴磁链，打开文件列表，按集勾选正片和字幕，预览整理后的名称，再把任务交给下载器。下载结束后，粽子湾把文件归档到配置好的目录，首页会显示哪些任务完成、哪些文件整理失败。

[![粽子湾首页，包含资源搜索、推荐入口和任务列表](docs/image/ZongziBay_home.png)](docs/image/ZongziBay_home.png)

[手机首页](docs/image/home_mobile.png) · [资源搜索详情](docs/image/resource_detail.png) · [磁链解析与任务设置](docs/image/magnet_files.png) · [下载器设置](docs/image/settings_downloader.png)

截图使用示例数据。

## 从搜片到归档

1. **找资源。** 在首页查电影或剧集，查看 TMDB 海报与简介，再去海盗湾或动漫花园找片源。番剧推荐可以按 Bangumi 的放送日历浏览。手里已有磁链时，可以直接解析。
2. **选文件、定名字。** 列表里可以按格式和标签筛选，树形视图里也可以一次勾选整个文件夹。「智能重命名」会在提交前生成归档名称，支持按电影、剧集、番剧分别设置模板。
3. **下载并归档。** 任务交给 qBittorrent、Transmission 或 Aria2。电影、剧集和番剧可以各用一套下载和归档目录。需要字幕时，可通过 Assrt 搜索、下载并归档。

如果将归档目录设为 `/media/剧集`，默认模板会将第 1 季第 3 集整理到下面的路径。

```text
/media/剧集/城市夜航/Season 1/城市夜航 S01E03.mkv
```

## Docker 部署

准备好 Docker，以及一个粽子湾可以访问的下载器 Web API 或 RPC 地址。镜像提供 `amd64` 和 `arm64` 版本。[Docker Hub](https://hub.docker.com/r/polarws/zongzibay)

```bash
docker run -d \
  --name zongzibay \
  --restart unless-stopped \
  -p 8000:8000 \
  -v /srv/zongzibay/config:/app/config \
  -v /srv/media:/media \
  -v /srv/downloads:/downloads \
  polarws/zongzibay:latest
```

将 `-v` 左侧换成 NAS 上的实际目录。`/app/config` 保存配置和 SQLite 数据库。若下载器与粽子湾都在容器中，建议让两边通过同一个容器内路径访问下载目录，例如都挂到 `/downloads`，并给粽子湾的 `/media` 挂载归档目录。

启动后打开 `http://服务器地址:8000`。在初始化向导里创建管理员，选择下载器，填好下载与归档目录，再运行连接测试。qBittorrent 和 Transmission 支持通过下载器移动归档，Aria2 使用复制归档。[安装与首次配置](docs/usage_guide.md)

## API 与 MCP

在「设置 → MCP」创建令牌后，可以复制连接配置到 MCP 客户端。连接地址是 `http://服务器地址:8000/mcp/sse`，支持资源搜索、磁链解析和任务查询等工具。[MCP 工具定义](app/mcp/server.py)

## 文档

- [获取 TMDB 和 Assrt 密钥](docs/api_keys_guide.md)
- [镜像构建与发版](docs/release.md)

## 开发与测试

后端在 `app/`，使用 FastAPI 和 SQLite。Nuxt 4 前端在 `web/`，开发时将 `/api` 代理到本地的 8000 端口。

```bash
python -m pip install -r requirements.txt
python -m pytest tests/ -q
npm --prefix web ci
npm --prefix web test
```

默认测试使用模拟服务，真实下载器和数据源联调方式见[测试说明](docs/readme_test.md)。

## 致谢

[TMDB](https://www.themoviedb.org/) · [Bangumi](https://bgm.tv/) · [海盗湾](https://thepiratebay.org/) · [动漫花园](https://animes.garden/) · [Anime Garden GitHub](https://github.com/animegarden) · [Assrt](https://assrt.net/) · [LinuxDo](https://linux.do/)

## 许可证

[MIT](LICENSE) · Copyright (c) 2026 PolarWS

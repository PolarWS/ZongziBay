<p align="center">
  <img src="docs/image/zongzibay_logo.svg" alt="ZongziBay" width="64">
</p>

<h1 align="center">ZongziBay 粽子湾</h1>

<p align="center">
  搜索片源、管理下载，智能命名，把文件整理到自己的媒体目录
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-64d86d?style=flat-square&amp;labelColor=24292f" alt="MIT 许可证"></a>
  <a href="https://hub.docker.com/r/polarws/zongzibay"><img src="https://img.shields.io/docker/pulls/polarws/zongzibay?style=flat-square&amp;logo=docker&amp;logoColor=white&amp;label=Docker%20Hub&amp;labelColor=24292f&amp;color=64d86d" alt="Docker Hub 拉取量"></a>
  <img src="https://img.shields.io/badge/Python-3.11%2B-64d86d?style=flat-square&amp;logo=python&amp;logoColor=white&amp;labelColor=24292f" alt="Python 3.11+">
  <img src="https://img.shields.io/badge/Nuxt-4-64d86d?style=flat-square&amp;logo=nuxt&amp;logoColor=white&amp;labelColor=24292f" alt="Nuxt 4">
</p>

![粽子湾首页，包含资源搜索、推荐入口和任务列表](docs/image/ZongziBay_home.png)

## 功能

| 功能 | 说明 |
| --- | --- |
| **找片源** | 在海盗湾和动漫花园搜种子，也能直接粘贴磁链。 |
| **看推荐** | 看电影和剧集的海报、简介、评分和榜单，按放送日历找新番。 |
| **选文件** | 展开磁链里的文件列表，挑正片和字幕，或勾选整个文件夹。 |
| **管理下载** | 把任务发给 qBittorrent、Transmission 或 Aria2，查看下载、做种和失败原因。 |
| **改名和归档** | 按片名、年份或季集编号生成文件名，确认后自动归档到指定目录。 |
| **找字幕** | 在 Assrt 搜字幕，可以下载整包，也可以只选需要的文件。 |
| **网页设置** | 在浏览器里改下载器、保存目录和命名规则，也能切换深色模式。 |
| **连接 MCP** | 在 MCP 客户端里搜片源、解析磁链、创建和查看下载任务。 |

例如，《城市夜航》第 1 季第 3 集可以整理成 `城市夜航/Season 1/城市夜航 S01E03.mkv`。

## Docker 部署

准备好 Docker，以及一个粽子湾可以访问的下载器 Web API 或 RPC 地址。镜像提供 `amd64` 和 `arm64` 版本。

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

飞牛 OS 用户可参照实际界面配置容器。[飞牛 OS 图文部署](https://blog.polarws.moe/articlePage/21)

## API 与 MCP

在「设置 → MCP」创建令牌后，可以复制连接配置到 MCP 客户端。连接地址是 `http://服务器地址:8000/mcp/sse`，支持资源搜索、磁链解析和任务查询等工具。[MCP 工具定义](app/mcp/server.py)

## 文档

- [获取 TMDB 和 Assrt 密钥](docs/api_keys_guide.md)
- [版本发布记录](https://github.com/PolarWS/ZongziBay/releases)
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

## 数据来源和友链

感谢这些项目提供接口，也感谢 LinuxDo 社区的支持。

| 用途 | 名称 | 链接 |
| --- | --- | --- |
| 电影和剧集元数据、推荐榜单 | TMDB（The Movie Database） | [官网](https://www.themoviedb.org/) |
| 电影和剧集种子搜索 | 海盗湾（The Pirate Bay） | [官网](https://thepiratebay.org/) |
| 动漫种子搜索 | 动漫花园（Anime Garden） | [GitHub](https://github.com/animegarden) · [镜像站](https://animes.garden/) |
| 字幕搜索与下载 | 射手网（伪）（Assrt） | [官网](https://assrt.net/) |
| 放送周历与季度新番 | Bangumi（番组计划） | [官网](https://bgm.tv/) · [API](https://github.com/bangumi/api) |
| 社区支持 | LinuxDo | [社区](https://linux.do/) |

## 许可证

[MIT](LICENSE) · Copyright (c) 2026 PolarWS

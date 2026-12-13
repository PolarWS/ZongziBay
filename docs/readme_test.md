# 测试说明

## 后端测试（pytest）

### 测试文件总览

| 文件 | 覆盖范围 |
|------|----------|
| `test_api.py` | **API 冒烟**：健康检查及版本响应头、登录/失败、Cookie 设置、Refresh Token 刷新/无效/拒绝Access Token、Logout、Cookie+Header 双通道认证、中间件拦截、白名单放行（system/status, env-config, existing-config）、任务列表、通知列表、系统路径 |
| `test_security.py` | **JWT + 密码**：`create_access_token`/`create_refresh_token` 生成与解析、过期校验、Token 类型隔离（access/refresh 互斥）、`decode_refresh_token` 拒绝 Access Token、bcrypt `hash_password`/`verify_password`/`is_hashed`、旧版 PBKDF2 兼容验证（`is_pbkdf2_hash`）、明文密码回退、超长密码截断 |
| `test_auth_middleware.py` | **认证中间件**：白名单路径确认、`_verify_token_sync` 6 种场景（有效/Refresh拦截/无效/空值/用户名不匹配/无sub）、`_unauthorized` 响应格式 |
| `test_config.py` | **配置**：`_deep_merge_default` 合并、`Config.get` 点号键、`_all_keys_set` 叶子键、环境变量覆盖（ZONGZI_*，含 bool/int 类型转换） |
| `test_password_hash.py` | **PBKDF2 密码哈希**：`hash_password`（默认/自定义迭代/指定盐值/空密码异常）、`verify_password`（正确/错误/明文回退/Unicode/超长）、`_parse_hash`（有效/错误格式/边界）、`is_password_hash`、`PasswordHash` 编解码 |
| `test_rate_limiter.py` | **登录限流器**：单例模式、滑动窗口内放行、超限封禁、不同 IP 独立、封禁期满恢复、手动重置、mock time 模拟时间推进、窗口过期、过期清理 |
| `test_schemas.py` | **数据模型**：`ErrorCode` 枚举、`BaseResponse.success/fail`、`BusinessException` 构造（code/data/precedence）、Auth/Bangumi/TMDB Pydantic 模型校验 |
| `test_handlers.py` | **异常处理器**：`BusinessException` → BaseResponse、参数校验异常 → 40000、HTTP 异常 → 对应状态码、全局兜底 → 50000 |
| `test_qb_task.py` | **任务服务 + 监控**：`_append_trackers`、按 type 路径解析、`_norm_path` 路径规范化、`push_to_qb`（新任务/已存在跳过+恢复/路径不匹配+set_location/添加失败）、`cancel_task`（下载中删文件/做种中判断/已完成拒绝）、`_map_status`（含 checking/queuedUP/pausedUP）、qB 模拟（无种子时同步/重推、状态更新） |
| `test_task_monitor.py` | **任务监控**：单文件/嵌套/目录检测、移动 vs 复制决策、字幕任务移动/复制/重命名/源清理/目标已存在跳过、`_process_copy` 复制（含 file_tasks / 无 file_tasks 全目录复制） |
| `test_magnet_service.py` | **磁力**：`normalize_info_hash`（40/32 位、非法输入）、`MagnetService._append_trackers`（mock config） |
| `test_bangumi_service.py` | **Bangumi 番剧服务**（mock HTTP）：`get_calendar` 每日放送、`get_season` 历史季度（分页/TV/WEB过滤/去重/日期未定归类）、`get_subject` 条目详情、`_pick_image` 封面选择、`_weekday_from_date` 日期→星期 |
| `test_bangumi_poster.py` | **Bangumi 海报 API**：WebP 裁切、尺寸和缓存、参数校验、上游超时、图片下载大小限制 |
| `test_update_service.py` | **在线更新**：版本排序、架构匹配、重启后的状态、安装包校验和切换、平台检查、API Token 权限 |
| `test_tmdb_service.py` | **TMDB 服务**（mock tmdbv3api）：搜索电影/剧集/混合、详情（含演员阵容）、英文标题提取（主标题/alternative_titles fallback）、趋势/热门/高分/TopRated/番剧、搜索建议补全、`reload_config` 域名配置 |
| `test_anime_garden_service.py` | **动漫花园服务**（mock HTTP）：`get_teams` 字幕组列表、`search` 关键字搜索/分页/字幕组筛选/空结果 |
| `test_piratebay_service.py` | **海盗湾服务**（mock HTTP）：`search` 关键字搜索、`_fix_name` 名称修正、`_generate_magnet_link` 磁链生成、params 模板解析、无结果/部分解析错误处理 |
| `test_assrt_service.py` | **ASSRT 字幕服务**（mock HTTP）：`search_subs`（关键词/文件/无封装）、`get_sub_detail`（含 filelist/producer）、`get_similar_subs`、`get_quota`、错误码处理（509/429）、Token 可用性检查、下载路径解析 |
| `test_mcp_search_torrents.py` | **MCP 搜索工具**：`search_torrents` 的 Anime Garden 分支（`search()` 返回 dict 而非列表的回归）、体积格式化为人类可读、字幕组展示、上游异常不炸工具、空结果 |
| `test_anime_garden_service.py`（新增用例） | **上游字段漂移回归**：响应缺顶层 `complete`、资源缺字段时降级补齐、缺磁链条目跳过、分页缺 `complete` 兜底 |
| `test_live_providers.py` | **真实服务商接口联调**（默认跳过）：TMDB（内置默认 key：搜索/详情/英文标题/发现）、ASSRT（内置 token：配额/搜索/详情，509 限流自动跳过）、Anime Garden（真实响应解析/搜索/字幕组）、Bangumi（每日放送/条目详情）、PirateBay（种子搜索，网络不可达自动跳过） |

### 运行方式

```bash
# 全部测试
python -m pytest tests/ -v

# 仅 API
python -m pytest tests/test_api.py -v

# 仅认证/安全
python -m pytest tests/test_security.py tests/test_auth_middleware.py -v

# 仅密码哈希
python -m pytest tests/test_password_hash.py -v

# 仅限流器
python -m pytest tests/test_rate_limiter.py -v

# 仅服务层 mock 测试
python -m pytest tests/test_bangumi_service.py tests/test_tmdb_service.py tests/test_anime_garden_service.py tests/test_piratebay_service.py tests/test_assrt_service.py -v

# 仅任务与 qB 模拟
python -m pytest tests/test_qb_task.py tests/test_task_monitor.py -v

# 仅在线更新与 Bangumi 海报回归
python -m pytest tests/test_update_service.py tests/test_bangumi_poster.py -v

# 真实服务商接口联调（会真的打外部接口，默认跳过）
ZONGZI_LIVE_TESTS=1 python -m pytest tests/test_live_providers.py -v
# Windows PowerShell:
#   $env:ZONGZI_LIVE_TESTS=1; python -m pytest tests/test_live_providers.py -v

# 只跑真实接口里的某一类
ZONGZI_LIVE_TESTS=1 python -m pytest tests/test_live_providers.py -v -k AnimeGarden
```

### 为什么联调用例默认跳过

这些用例用「默认给用户使用」的公共 key/token 打真实接口。放进每次 CI 会撞限流
（ASSRT 509 / TMDB 429），上游抖动也会让 PR 无端变红，所以默认跳过、需要时手动触发。
用例会校验页面和工具依赖的响应字段，便于发现上游接口结构变化。

---

## 前端测试（Vitest）

| 文件 | 覆盖范围 |
|------|----------|
| `utils/__tests__/renamer.test.ts` | **V2 智能重命名**（58 用例）：`getExt`、`parseYearFromFilename`、`applyTemplate`、电影/剧集/番剧模式、SxxExx/1x05/E0S01/中文集数/方括号集数、分辨率过滤、Season 0/OVA、字幕语言检测（CHS/CHT/JP/EN/双语/字幕组名过滤）、自定义模板、force overrides、**9 个流程测试**（美剧多集+字幕、番剧字幕匹配、电影+多语言字幕+Sample、剧场版电影格式、嵌套目录季号提取、OVA 特别篇、动漫花园中日双语繁简、全部 unchecked、default 兜底） |
| `utils/__tests__/crypto.test.ts` | **SHA-256**（6 用例）：hex 长度、确定性、不同输入、空字符串、中文、已知向量验证 |
| `utils/__tests__/envConfigPrefill.test.ts` | **环境变量预填**：下载器和已有配置的合并 |
| `utils/__tests__/recommendListCache.test.ts` | **推荐列表缓存**：旧缓存隔离、读写、过期与有效期设置 |
| `components/__tests__/BangumiPoster.test.ts` | **海报组件**：高分屏地址、原图回退、占位 |
| `components/__tests__/SearchResultRow.test.ts` | **搜索结果行**：从标题或整行打开详情，磁力操作点击独立处理 |

### 运行方式

```bash
cd web
npm ci

# 全部测试
npm run test

# 持续监听模式
npm run test:watch

# 仅重命名测试
npx vitest run app/utils/__tests__/renamer.test.ts

# 仅加密测试
npx vitest run app/utils/__tests__/crypto.test.ts

# 仅组件测试
npm run test -- app/components/__tests__
```

---

## CI/CD

GitHub Actions 工作流（`.github/workflows/test.yml`）在推送或提交 PR 到 `main`、`master`、`develop` 时运行，也检查目标为 `release` 的 PR。

- **后端**运行 Python 3.11 和 3.12 的默认 pytest 套件。
- **前端**使用 Node 24 运行 Vitest 和 `npm run generate`，并检查生成的入口页面。

两个任务并行执行，后端矩阵会分别报告各 Python 版本的结果。同一分支或 PR 更新时，CI 取消同类事件的旧运行。

---

## 测试环境

- 后端会话在临时数据目录中创建配置和 SQLite 数据库。异步测试使用 `pytest.ini` 中的 `asyncio_mode = auto`。
- 前端测试使用 `happy-dom` 模拟浏览器环境，以 Git 中的测试文件为准。
- 默认套件模拟外部 HTTP 服务和下载器。设置 `ZONGZI_LIVE_TESTS=1` 后可运行真实服务商联调。
- qBittorrent、Transmission 和 Aria2 的全链路测试需要运行 Docker 环境。见 [Docker 测试环境](docker-compose-test-env.md)。

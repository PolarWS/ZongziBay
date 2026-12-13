import logging
import os
import re
import time
import urllib.parse
from typing import List

from app.core.config import config
from app.core.db import db
from app.core.downloader.manager import downloader_manager
from app.core.logging_config import exception_summary
from app.schemas.base import BusinessException, ErrorCode
from app.schemas.notification import NotificationType
from app.schemas.task import AddTaskRequest
from app.services.download_path import ensure_download_dir
from app.services.magnet_service import normalize_info_hash

logger = logging.getLogger(__name__)


class TaskService:
    """下载任务创建、取消等核心业务"""

    def __init__(self):
        self.reload_config()

    def reload_config(self) -> None:
        """从当前运行时配置刷新下载器后端与 trackers（设置页保存后可立即生效）。"""
        self.trackers = config.get("trackers", []) or []
        # 连接参数变更后重建后端实例
        downloader_manager.reload()
        self.qb_client = downloader_manager.get_backend()

    @staticmethod
    def _append_trackers(magnet_link: str, trackers: List[str]) -> str:
        """在磁力链接后追加 tracker 列表"""
        if not magnet_link or not trackers:
            return magnet_link or ""
        result = magnet_link.rstrip("&")
        for tr in trackers:
            if tr:
                result += f"&tr={urllib.parse.quote(tr, safe='')}"
        return result

    def _supports_paused_metadata(self) -> bool:
        """后端是否支持「暂停添加时拉取元数据」（Aria2 不支持 → 降级全量下载）"""
        caps = getattr(self.qb_client, "capabilities", None)
        if caps is None:
            return True
        return bool(getattr(caps, "supports_paused_metadata", True))

    def _supports_file_selection(self) -> bool:
        """后端是否支持在下载时选择部分文件"""
        caps = getattr(self.qb_client, "capabilities", None)
        if caps is None:
            return True
        return bool(getattr(caps, "supports_file_selection", True))

    def _supports_runtime_file_selection(self) -> bool:
        """后端是否支持「运行态选文件」：不暂停添加，等元数据就绪后再设优先级"""
        caps = getattr(self.qb_client, "capabilities", None)
        if caps is None:
            return False
        return bool(getattr(caps, "supports_runtime_file_selection", False))

    def add_task(self, request: AddTaskRequest) -> int:
        """添加下载任务。立即写入 DB 并返回,后台由 task_monitor 异步推送到 qBittorrent."""
        # 0. 提取 Hash 并检查是否已存在
        torrent_hash = None
        if request.sourceUrl.startswith("magnet:?"):
            match = re.search(r'xt=urn:btih:([a-zA-Z0-9]+)', request.sourceUrl)
            if match:
                torrent_hash = normalize_info_hash(match.group(1))

        if torrent_hash:
            # 1. 检查 DB 中是否已有此 Hash 的活跃任务，若有则复用
            existing_db_tasks = db.get_tasks_by_hash(torrent_hash)
            active_task = next((
                t for t in existing_db_tasks
                if t['taskStatus'] not in ('completed', 'error', 'paused', 'cancelled', 'fetching_metadata_failed')
            ), None)
            if active_task:
                logger.debug("复用活跃下载任务 task_id=%s", active_task['id'])
                return active_task['id']

            # 2. 检查 qBittorrent 中是否已存在该任务
            existing_info = self.qb_client.get_torrent_info(torrent_hash)
            if existing_info:
                logger.debug("下载器已有该种子 hash=%s status=%r", torrent_hash, existing_info.get('state'))

        # 3. 确定路径
        if request.type == 'tv':
            default_source = config.get("paths.tv_download_path", "/dl/tv")
            default_target = config.get("paths.tv_target_path", "/nas/tv")
        elif request.type == 'anime':
            default_source = config.get("paths.anime_download_path", "/dl/anime")
            default_target = config.get("paths.anime_target_path", "/nas/anime")
        elif request.type == 'movie':
            default_source = config.get("paths.movie_download_path", "/dl/movies")
            default_target = config.get("paths.movie_target_path", "/nas/movies")
        else:
            default_source = config.get("paths.default_download_path", "/downloads")
            default_target = config.get("paths.default_target_path", "/downloads")

        if request.sourcePath:
            if os.path.isabs(request.sourcePath):
                source_path = request.sourcePath
            else:
                source_path = os.path.join(default_source, request.sourcePath).replace('\\', '/')
        else:
            source_path = default_source

        if request.targetPath:
            if os.path.isabs(request.targetPath):
                target_path = request.targetPath
            else:
                target_path = os.path.join(default_target, request.targetPath).replace('\\', '/')
        else:
            target_path = default_target

        # 4. 立即写入 DB（状态：获取下载信息），不等待 qB 推送 —— 由 task_monitor 异步处理
        conn = db.get_conn()
        try:
            # 若 qB 中已存在，直接以 downloading 录入
            initial_status = "downloading" if (torrent_hash and self.qb_client.get_torrent_info(torrent_hash)) else "fetching_metadata"

            task_id = db.insert_download_task(
                taskName=request.taskName,
                taskInfo=request.taskInfo,
                sourceUrl=request.sourceUrl,
                sourcePath=source_path,
                targetPath=target_path,
                taskStatus=initial_status,
                commit=False
            )
            if request.file_tasks:
                for file_task in request.file_tasks:
                    db.insert_file_task(
                        downloadTaskId=task_id,
                        sourcePath=file_task.sourcePath,
                        targetPath=file_task.targetPath,
                        file_rename=file_task.file_rename,
                        file_status="pending",
                        commit=False
                    )

            conn.commit()
            logger.info("下载任务已创建 task_id=%s status=%s files=%s",
                        task_id, initial_status, len(request.file_tasks or []))

            if initial_status == "downloading":
                # qB 中已存在，直接推送文件过滤
                db.insert_notification(title="添加任务成功", content=f"任务 {request.taskName} 已开始下载", type=NotificationType.SUCCESS.value)
            else:
                db.insert_notification(title="任务已创建", content=f"任务 {request.taskName} 正在推送到 qB…", type=NotificationType.INFO.value)
            return task_id

        except Exception as e:
            logger.error(f"[TaskService] 添加任务异常, 执行回滚: {e}")
            conn.rollback()
            if isinstance(e, BusinessException):
                raise e
            raise BusinessException(code=ErrorCode.OPERATION_ERROR, message=f"添加任务失败: {str(e)}")

    def push_to_downloader(self, task_id: int, source_url: str, source_path: str, torrent_hash: str = None, file_tasks: list = None) -> bool:
        """推送任务到下载器，不处理 DB 事务"""
        try:
            # 如果之前已经检测到任务存在，则跳过 add_torrent
            is_new_task = True
            if not torrent_hash and source_url.startswith("magnet:?"):
                match = re.search(r'xt=urn:btih:([a-zA-Z0-9]+)', source_url)
                if match:
                    torrent_hash = normalize_info_hash(match.group(1))

            if torrent_hash:
                 existing_info = self.qb_client.get_torrent_info(torrent_hash)
                 if existing_info:
                     logger.debug("下载器已有任务 task_id=%s hash=%s", task_id, torrent_hash)
                     is_new_task = False
                     
                     # 如果现有任务路径不一致，尝试更新路径
                     existing_save_path = existing_info.get('save_path', '')
                     if existing_save_path and source_path and self._norm_path(existing_save_path) != self._norm_path(source_path):
                         logger.debug("尝试更新下载目录 task_id=%s source=%r target=%r", task_id, existing_save_path, source_path)
                         try:
                             self.qb_client.set_location(torrent_hash, source_path)
                         except Exception as e:
                             logger.warning("更新下载目录失败 task_id=%s error=%s", task_id, exception_summary(e))

                     # 如果需要过滤文件，即使是旧任务也尝试重新设置优先级
                     # 任务已存在且元数据已就绪，不依赖"暂停拉元数据"，只需后端支持文件选择
                     if file_tasks and self._supports_file_selection():
                         try:
                             self._filter_torrent_files(torrent_hash, file_tasks)
                         except Exception as e:
                             logger.warning("现有任务文件筛选失败 task_id=%s error=%s", task_id, exception_summary(e))
                     
                     # 无论是否过滤文件，都确保任务处于运行状态
                     try:
                         self.qb_client.resume_torrents(torrent_hash)
                     except Exception as e:
                         logger.warning("恢复现有任务失败 task_id=%s error=%s", task_id, exception_summary(e))

            if is_new_task:
                # 能力感知：需要选文件时，按后端能力决定流程。
                supports_paused_metadata = self._supports_paused_metadata()
                can_select_files = bool(file_tasks) and self._supports_file_selection()

                # 暂停态也能拉元数据（qBittorrent）：暂停添加 → 等元数据 → 筛选 → 恢复
                pause_to_filter = can_select_files and supports_paused_metadata
                # 只有运行态才拉得到元数据（Transmission）：正常添加 → 等元数据 → 筛选
                filter_after_start = (
                    can_select_files
                    and not supports_paused_metadata
                    and self._supports_runtime_file_selection()
                )

                if (pause_to_filter or filter_after_start) and not torrent_hash:
                    raise BusinessException(code=ErrorCode.PARAMS_ERROR, message="无法从链接解析Hash，不支持文件选择")
                # 其余情况（如 Aria2）无法在下载中选文件，降级为全量下载
                # （完成后由复制归档模式挑选/重命名需要的文件）。

                # 下载时追加 trackers 到磁力链接
                download_url = self._append_trackers(source_url, self.trackers)

                # source_path 一般还不存在，靠下载器自己建；但若上级目录是本程序以
                # root 预建的，下载器（容器内多为 abc=1000）会 Permission denied，
                # 任务直接变 error。先建好并放权，失败不影响下载。
                ensure_download_dir(source_path)

                # 为避免只选部分文件时 qB 生成多余"种子名子目录"，统一使用 NoSubfolder
                success = self.qb_client.add_torrent(
                    urls=download_url,
                    save_path=source_path,
                    is_paused=pause_to_filter,
                    content_layout="NoSubfolder",
                )
                if not success:
                    raise BusinessException(code=ErrorCode.OPERATION_ERROR, message="无法添加到下载器")

                if pause_to_filter or filter_after_start:
                    try:
                        self._filter_torrent_files(torrent_hash, file_tasks)  # 设置选中 1，未选 0
                        if pause_to_filter:
                            # 运行态筛选的后端本就没暂停，无需恢复
                            self.qb_client.resume_torrents(torrent_hash)
                    except Exception as e:
                        logger.warning("下载任务文件筛选失败 task_id=%s error=%s", task_id, exception_summary(e))
                        raise BusinessException(code=ErrorCode.OPERATION_ERROR, message=f"过滤文件失败: {e}")

            logger.info("下载任务已提交 task_id=%s backend=%s reused=%s", task_id, downloader_manager.active, not is_new_task)
            return True
        except Exception as e:
            logger.debug("提交下载任务失败 task_id=%s backend=%s error=%s",
                         task_id, downloader_manager.active, exception_summary(e))
            if isinstance(e, BusinessException):
                raise e
            return False

    def push_to_qb(self, task_id: int, source_url: str, source_path: str, torrent_hash: str = None, file_tasks: list = None) -> bool:
        """旧方法名兼容别名（已重命名为 push_to_downloader）"""
        return self.push_to_downloader(task_id, source_url, source_path, torrent_hash, file_tasks)

    def cancel_task(self, task_id: int) -> bool:
        """取消任务：下载中/等待中可取消并删文件；做种中可取消并从 qB 移除（不删文件，适合复制完成的任务）"""
        task = db.get_download_task_by_id(task_id)
        if not task:
            raise BusinessException(code=ErrorCode.NOT_FOUND_ERROR, message="任务不存在")
        status = task.get('taskStatus') or ''
        if status not in ('downloading', 'pending', 'seeding', 'paused', 'fetching_metadata', 'fetching_metadata_failed'):
            raise BusinessException(code=ErrorCode.OPERATION_ERROR, message="只有活跃状态的任务可以取消")

        source_url = task['sourceUrl']
        torrent_hash = None
        if source_url and (source_url.startswith("magnet:?") or source_url.startswith("magnet:")):
            match = re.search(r'xt=urn:btih:([a-zA-Z0-9]+)', source_url)
            if match:
                torrent_hash = normalize_info_hash(match.group(1))

        if torrent_hash:
            try:
                # 做种中取消：若文件已在目标目录（qb 移动过）则不删文件；若仍在临时下载目录则删文件
                if status == 'seeding':
                    delete_files = self._seeding_files_in_temp_folder(torrent_hash, task)
                else:
                    delete_files = True
                self.qb_client.delete_torrents(torrent_hash, delete_files=delete_files)
                # 确认 qB 已移除后再更新 DB 和发通知（做种时轮询几次）
                if status == 'seeding':
                    for _ in range(5):
                        time.sleep(0.5)
                        if not self.qb_client.get_torrent_info(torrent_hash):
                            break
                    else:
                        if self.qb_client.get_torrent_info(torrent_hash):
                            raise BusinessException(
                                code=ErrorCode.OPERATION_ERROR,
                                message="qBittorrent 中仍存在该任务，取消失败，请稍后重试"
                            )
                logger.debug("已请求下载器删除任务 task_id=%s delete_files=%s", task_id, delete_files)
            except BusinessException:
                raise
            except Exception as e:
                logger.warning("下载器取消任务失败 task_id=%s backend=%s error=%s",
                               task_id, downloader_manager.active, exception_summary(e))
                raise BusinessException(code=ErrorCode.OPERATION_ERROR, message=f"从 qBittorrent 取消失败: {e}")

        db.update_download_task_status(task_id, "cancelled")
        db.update_file_tasks_by_download_task_id(task_id, "cancelled")
        logger.info("下载任务已取消 task_id=%s previous=%s", task_id, status)
        msg = "任务已取消（已从 qB 移除做种）" if status == 'seeding' else "任务已取消"
        db.insert_notification(title="任务已取消", content=f"任务 {task['taskName']} {msg}", type=NotificationType.WARNING.value)
        return True

    def _norm_path(self, p: str) -> str:
        """路径规范化便于比较"""
        if not p or not str(p).strip():
            return (p or "").strip()
        p = str(p).replace("\\", os.sep).replace("/", os.sep)
        p = os.path.normpath(p).rstrip(os.sep)
        if os.name == "nt":
            p = os.path.normcase(p)
        return p

    def _seeding_files_in_temp_folder(self, torrent_hash: str, task: dict) -> bool:
        """做种时文件是否仍在临时下载目录（True=在临时目录要删文件，False=已在目标目录不删）"""
        try:
            info = self.qb_client.get_torrent_info(torrent_hash)
            if not info:
                return True  # 拿不到信息时默认删文件
            current_save = (info.get("save_path") or "").replace("\\", "/")
            # 任务目标路径（与 task_monitor._get_task_qb_target_path 一致）
            final_target = (task.get("targetPath") or "").replace("\\", "/")
            file_tasks = db.get_file_tasks(task.get("id") or 0)
            if file_tasks:
                for ft in file_tasks:
                    ft_target = (ft.get("targetPath") or "").replace("\\", "/")
                    if ft_target:
                        final_target = (final_target.rstrip("/") + "/" + ft_target) if final_target else ft_target
                        break
            default_target = config.get("paths.default_target_path", "")
            if final_target and not (final_target.startswith("/") or (len(final_target) > 1 and final_target[1] == ":")):
                final_target = (default_target.rstrip("/") + "/" + final_target) if default_target else final_target
            final_target = final_target.replace("\\", "/")
            if not final_target:
                return True
            if self._norm_path(current_save) == self._norm_path(final_target):
                return False  # 已在目标目录，不删文件
            return True  # 仍在临时目录，删文件
        except Exception as e:
            logger.warning(f"[TaskService] 判断做种文件位置失败: {e}，默认删除临时文件")
            return True

    def _normalize_torrent_path(self, path: str) -> str:
        """统一路径分隔符并移除首尾斜杠"""
        if not path:
            return ""
        return path.replace('\\', '/').strip('/')

    def _filter_torrent_files(self, torrent_hash: str, file_tasks: list):
        """等待元数据并设置文件优先级（0=不下载，1=正常）"""
        timeout = 60
        start_time = time.time()
        metadata_fetched = False

        while time.time() - start_time < timeout:
            info = self.qb_client.get_torrent_info(torrent_hash)
            if info and info.get('total_size', 0) > 0:  # total_size > 0 表示元数据已获取
                metadata_fetched = True
                break
            time.sleep(1)

        if not metadata_fetched:
            raise Exception("获取种子元数据超时")

        files = self.qb_client.get_torrent_files(torrent_hash)
        if not files:
            raise Exception("种子文件列表为空")

        target_files = set()
        for ft in file_tasks:  # 构建需下载的文件路径集合
            # 兼容 Pydantic 对象和字典
            source_path = getattr(ft, 'sourcePath', None) or (ft.get('sourcePath') if isinstance(ft, dict) else None)
            if source_path:
                target_files.add(self._normalize_torrent_path(source_path))

        ids_to_download = []
        ids_to_skip = []
        
        logger.debug("开始筛选种子文件 hash=%s files=%s selected=%s", torrent_hash, len(files), len(target_files))
        for idx, f in enumerate(files):  # 按路径匹配分配优先级
            # 兼容各后端返回结构：
            # - qB: name 为完整相对路径（如 Folder/a.mkv）
            # - Transmission: name 为纯文件名，path 为完整路径
            # - Aria2: path 为绝对路径，name 为文件名
            f_path = self._normalize_torrent_path(f.get('path', '') or f.get('name', ''))
            f_name = self._normalize_torrent_path(f.get('name', ''))
            if not f_path and f_name:
                f_path = f_name

            # 1. 精确匹配（完整路径）
            if f_path in target_files:
                ids_to_download.append(idx)
                continue

            # 2. 文件名级精确匹配（Transmission 场景：target=Folder/a.mkv, f_name=a.mkv）
            if f_name and f_name in target_files:
                ids_to_download.append(idx)
                continue

            # 3. 模糊匹配：处理 NoSubfolder 导致的根目录剥离或路径差异
            match_found = False
            for target_p in target_files:
                if not target_p:
                    continue
                # 如果路径是目标路径的后缀 (e.g. "a.mkv", Target: "Folder/a.mkv")
                if target_p.endswith('/' + f_path):
                    match_found = True
                    break
                # 如果目标路径是路径的后缀 (e.g. "Folder/a.mkv", Target: "a.mkv")
                if f_path.endswith('/' + target_p):
                    match_found = True
                    break
                # 文件名后缀匹配（Transmission 纯文件名 vs 目标完整路径）
                if f_name and f_name == target_p.rsplit('/', 1)[-1]:
                    match_found = True
                    break

            if match_found:
                ids_to_download.append(idx)
            else:
                ids_to_skip.append(idx)

        if ids_to_skip:
            self.qb_client.set_file_priority(torrent_hash, ids_to_skip, 0)
        if ids_to_download:
            self.qb_client.set_file_priority(torrent_hash, ids_to_download, 1)
        logger.debug("种子文件优先级已设置 hash=%s download=%s skipped=%s",
                     torrent_hash, len(ids_to_download), len(ids_to_skip))


task_service = TaskService()

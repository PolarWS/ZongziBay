import logging
import os
import sqlite3
import threading
import time
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from app.core.config import config
from app.schemas.notification import NotificationType

logger = logging.getLogger(__name__)


class Database:
    """
    数据库管理类 (SQLite)
    负责数据库连接、初始化以及所有的数据 CRUD 操作。
    使用线程本地连接，避免多请求共用同一连接导致的串行等待，API 之间互不阻塞。
    """

    def __init__(self):
        # 与当前 config.yml 同目录（如 Docker 下 config/ZongziBay.db），不在设置页可改
        self.db_path = config.get_database_file_path()
        root_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        self.schema_path = os.path.join(root_dir, "sql", "main.sql")
        if not os.path.exists(self.schema_path):
            self.schema_path = os.path.join(root_dir, "sql", "create_table.sql")
        self._local = threading.local()

    def get_conn(self) -> sqlite3.Connection:
        """获取当前线程的数据库连接（每线程一个，避免多请求互相阻塞）"""
        if not hasattr(self._local, "conn") or self._local.conn is None:
            self._local.conn = sqlite3.connect(self.db_path, check_same_thread=False)
            self._local.conn.row_factory = sqlite3.Row
        return self._local.conn

    def init_db(self) -> None:
        """
        初始化数据库
        如果表不存在，则从 create_table.sql 创建
        """
        conn = self.get_conn()
        cur = conn.cursor()
        try:
            cur.execute("SELECT 1 FROM download_task LIMIT 1")
            return
        except sqlite3.OperationalError:
            pass

        if os.path.exists(self.schema_path):
            try:
                start = time.perf_counter()
                logger.debug("开始初始化数据库 path=%r schema=%r", self.db_path, self.schema_path)

                with open(self.schema_path, "r", encoding="utf-8") as f:
                    sql_text = f.read()

                # sqlite_sequence 是 SQLite 内置表（AUTOINCREMENT 才会出现），不能被 DROP/CREATE。
                # 一些导出的 schema 会包含 sqlite_sequence 的 DDL/DML，这里统一跳过，避免初始化失败。
                raw_statements = [s.strip() for s in sql_text.split(";")]
                statements: List[str] = []
                skipped = 0
                for s in raw_statements:
                    if not s:
                        continue
                    if "sqlite_sequence" in s:
                        skipped += 1
                        continue
                    statements.append(s)

                logger.debug("准备执行数据库初始化脚本 statements=%s skipped=%s", len(statements), skipped)

                # 逐条执行，便于输出创建过程日志，并精确定位失败语句
                for idx, stmt in enumerate(statements, start=1):
                    logger.debug("执行数据库初始化语句 index=%s total=%s", idx, len(statements))
                    cur.execute(stmt)

                conn.commit()
                elapsed_ms = int((time.perf_counter() - start) * 1000)
                logger.info("数据库初始化完成 elapsed_ms=%s", elapsed_ms)
            except Exception:
                conn.rollback()
                logger.exception("数据库初始化失败 path=%r schema=%r", self.db_path, self.schema_path)
        else:
            logger.error("未找到数据库初始化脚本 schema=%r", self.schema_path)

    def insert_download_task(
        self, 
        taskName: str, 
        taskInfo: str, 
        sourceUrl: str, 
        sourcePath: str, 
        targetPath: str, 
        taskStatus: str, 
        commit: bool = True
    ) -> int:
        """
        插入新的下载任务
        """
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        conn = self.get_conn()
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO download_task (taskName, taskInfo, sourceUrl, sourcePath, targetPath, taskStatus, createTime, updateTime, isDelete) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
            (taskName, taskInfo, sourceUrl, sourcePath, targetPath, taskStatus, now, now),
        )
        if commit:
            conn.commit()
        return cur.lastrowid

    def get_download_tasks(self, page: int = 1, page_size: int = 10) -> Tuple[List[Dict[str, Any]], int]:
        """
        分页获取下载任务列表
        Returns: (tasks, total_count)
        """
        offset = (page - 1) * page_size
        conn = self.get_conn()
        cur = conn.cursor()
        
        # Count total
        cur.execute("SELECT COUNT(*) FROM download_task WHERE isDelete = 0")
        total = cur.fetchone()[0]
        cur.execute(
            "SELECT * FROM download_task WHERE isDelete = 0 ORDER BY createTime DESC LIMIT ? OFFSET ?",
            (page_size, offset)
        )
        rows = cur.fetchall()
        tasks = [dict(row) for row in rows]
        for task in tasks:
            cur.execute("SELECT * FROM file_task WHERE downloadTaskId = ?", (task['id'],))
            ft_rows = cur.fetchall()
            task['file_tasks'] = [dict(r) for r in ft_rows]

        return tasks, total

    def get_download_task_by_id(self, task_id: int) -> Optional[Dict[str, Any]]:
        """根据 ID 获取下载任务"""
        conn = self.get_conn()
        cur = conn.cursor()
        cur.execute("SELECT * FROM download_task WHERE id = ? AND isDelete = 0", (task_id,))
        row = cur.fetchone()
        if row:
            return dict(row)
        return None

    def update_download_task_status(self, task_id: int, status: str) -> bool:
        """更新下载任务状态"""
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        conn = self.get_conn()
        cur = conn.cursor()
        cur.execute(
            "UPDATE download_task SET taskStatus = ?, updateTime = ? WHERE id = ?",
            (status, now, task_id)
        )
        conn.commit()
        return cur.rowcount > 0
        
    def get_tasks_by_hash(self, torrent_hash: str) -> List[Dict[str, Any]]:
        """根据 Hash 获取所有相关的任务"""
        conn = self.get_conn()
        cur = conn.cursor()
        # 匹配 taskName (可能存的是 Hash) 或 sourceUrl 中的 Hash
        cur.execute(
            "SELECT * FROM download_task WHERE isDelete = 0 AND (taskName = ? OR sourceUrl LIKE ?)",
            (torrent_hash, f"%{torrent_hash}%")
        )
        rows = cur.fetchall()
        return [dict(row) for row in rows]
        
    def get_active_tasks(self) -> List[Dict[str, Any]]:
        """获取所有未完成的任务 (downloading, moving, seeding 等)"""
        conn = self.get_conn()
        cur = conn.cursor()
        cur.execute(
            "SELECT * FROM download_task WHERE isDelete = 0 AND taskStatus NOT IN ('completed', 'error', 'paused', 'cancelled', 'fetching_metadata_failed')"
        )
        rows = cur.fetchall()
        return [dict(row) for row in rows]

    def update_task_status(
        self, task_id: int, status: str, progress: float = None, *, expected_status: str | None = None
    ) -> bool:
        """更新任务状态和进度"""
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        conn = self.get_conn()
        assignments = ["taskStatus = ?", "updateTime = ?"]
        params = [status, now]
        if progress is not None:
            assignments.append("taskInfo = ?")
            params.append(f"{progress:.1f}%")
        where = "id = ?"
        params.append(task_id)
        if expected_status is not None:
            where += " AND taskStatus = ? AND isDelete = 0"
            params.append(expected_status)
        cur = conn.execute(f"UPDATE download_task SET {', '.join(assignments)} WHERE {where}", params)
        conn.commit()
        return cur.rowcount > 0

    def insert_file_task(
        self, 
        downloadTaskId: int, 
        sourcePath: str, 
        targetPath: str, 
        file_rename: str, 
        file_status: str = 'pending', 
        commit: bool = True
    ) -> int:
        """
        插入文件操作任务
        """
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        conn = self.get_conn()
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO file_task (downloadTaskId, sourcePath, targetPath, file_rename, file_status, createTime, updateTime) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (downloadTaskId, sourcePath, targetPath, file_rename, file_status, now, now)
        )
        if commit:
            conn.commit()
        return cur.lastrowid

    def get_file_tasks(self, download_task_id: int) -> List[Dict[str, Any]]:
        """获取指定下载任务关联的文件任务"""
        conn = self.get_conn()
        cur = conn.cursor()
        cur.execute(
            "SELECT * FROM file_task WHERE downloadTaskId = ?",
            (download_task_id,)
        )
        rows = cur.fetchall()
        return [dict(row) for row in rows]

    def replace_file_tasks(self, download_task_id: int, file_tasks: List[Dict[str, Any]]) -> None:
        """Atomically replace placeholder file tasks after subtitle downloads finish."""
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        conn = self.get_conn()
        cur = conn.cursor()
        try:
            cur.execute("DELETE FROM file_task WHERE downloadTaskId = ?", (download_task_id,))
            for file_task in file_tasks:
                cur.execute(
                    """INSERT INTO file_task
                    (downloadTaskId, sourcePath, targetPath, file_rename, file_status, errorMessage, createTime, updateTime)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        download_task_id,
                        file_task.get("sourcePath", ""),
                        file_task.get("targetPath", ""),
                        file_task.get("file_rename", ""),
                        file_task.get("file_status", "pending"),
                        file_task.get("errorMessage"),
                        now,
                        now,
                    ),
                )
            conn.commit()
        except Exception:
            conn.rollback()
            raise

    def update_download_task_source_path(self, task_id: int, source_path: str) -> None:
        """Update the per-task working directory used by local subtitle downloads."""
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        conn = self.get_conn()
        cur = conn.cursor()
        cur.execute(
            "UPDATE download_task SET sourcePath = ?, updateTime = ? WHERE id = ?",
            (source_path, now, task_id),
        )
        conn.commit()

    def update_file_task_status(self, task_id: int, status: str, error_message: str = None) -> None:
        """更新文件任务状态"""
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        conn = self.get_conn()
        cur = conn.cursor()
        if error_message:
            cur.execute(
                "UPDATE file_task SET file_status = ?, errorMessage = ?, updateTime = ? WHERE id = ?",
                (status, error_message, now, task_id),
            )
        else:
            cur.execute(
                "UPDATE file_task SET file_status = ?, updateTime = ? WHERE id = ?",
                (status, now, task_id),
            )
        conn.commit()

    def update_file_task_source_path(self, file_task_id: int, source_path: str) -> None:
        """更新文件任务的源路径（用于字幕后台下载完成后回填文件名）"""
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        conn = self.get_conn()
        cur = conn.cursor()
        cur.execute(
            "UPDATE file_task SET sourcePath = ?, updateTime = ? WHERE id = ?",
            (source_path, now, file_task_id),
        )
        conn.commit()

    def update_download_task_name_and_status(
        self, task_id: int, task_name: str, status: str, task_info: Optional[str] = None
    ) -> None:
        """更新下载任务名称、状态，可选更新任务信息（用于字幕后台下载完成后）"""
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        conn = self.get_conn()
        cur = conn.cursor()
        if task_info is not None:
            cur.execute(
                "UPDATE download_task SET taskName = ?, taskInfo = ?, taskStatus = ?, updateTime = ? WHERE id = ?",
                (task_name, task_info, status, now, task_id),
            )
        else:
            cur.execute(
                "UPDATE download_task SET taskName = ?, taskStatus = ?, updateTime = ? WHERE id = ?",
                (task_name, status, now, task_id),
            )
        conn.commit()

    def update_file_tasks_by_download_task_id(self, download_task_id: int, status: str) -> None:
        """批量更新指定下载任务关联的所有文件任务状态"""
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        conn = self.get_conn()
        cur = conn.cursor()
        cur.execute(
            "UPDATE file_task SET file_status = ?, updateTime = ? WHERE downloadTaskId = ?",
            (status, now, download_task_id)
        )
        conn.commit()

    def insert_notification(
        self,
        title: str,
        content: str = None,
        type: str = NotificationType.INFO.value
    ) -> int:
        """插入新通知"""
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        conn = self.get_conn()
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO notification (title, content, type, isRead, createTime, isDelete) VALUES (?, ?, ?, 0, ?, 0)",
            (title, content, type, now)
        )
        conn.commit()
        return cur.lastrowid

    def get_notifications(self, page: int = 1, page_size: int = 20, is_read: bool = None) -> Tuple[List[Dict[str, Any]], int]:
        """分页获取通知"""
        offset = (page - 1) * page_size
        conn = self.get_conn()
        cur = conn.cursor()
        
        where_clause = "isDelete = 0"
        params = []
        if is_read is not None:
            where_clause += " AND isRead = ?"
            params.append(1 if is_read else 0)
        cur.execute(f"SELECT COUNT(*) FROM notification WHERE {where_clause}", params)
        total = cur.fetchone()[0]
        cur.execute(
            f"SELECT * FROM notification WHERE {where_clause} ORDER BY createTime DESC LIMIT ? OFFSET ?",
            params + [page_size, offset]
        )
        rows = cur.fetchall()
        return [dict(row) for row in rows], total

    def mark_notification_read(self, notification_id: int) -> bool:
        """标记单个通知为已读"""
        conn = self.get_conn()
        cur = conn.cursor()
        cur.execute("UPDATE notification SET isRead = 1 WHERE id = ?", (notification_id,))
        conn.commit()
        return cur.rowcount > 0

    def mark_all_notifications_read(self) -> int:
        """标记所有通知为已读"""
        conn = self.get_conn()
        cur = conn.cursor()
        cur.execute("UPDATE notification SET isRead = 1 WHERE isRead = 0 AND isDelete = 0")
        conn.commit()
        return cur.rowcount

    def get_unread_count(self) -> int:
        """获取未读通知数量"""
        conn = self.get_conn()
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM notification WHERE isRead = 0 AND isDelete = 0")
        return cur.fetchone()[0]

    def delete_notification(self, notification_id: int) -> bool:
        """逻辑删除通知"""
        conn = self.get_conn()
        cur = conn.cursor()
        cur.execute("UPDATE notification SET isDelete = 1 WHERE id = ?", (notification_id,))
        conn.commit()
        return cur.rowcount > 0

    # ---- API Token 管理 ----

    def ensure_api_token_table(self) -> None:
        """确保 api_token 表存在（兼容旧版本升级）"""
        conn = self.get_conn()
        cur = conn.cursor()
        try:
            cur.execute("SELECT 1 FROM api_token LIMIT 1")
        except sqlite3.OperationalError:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS "api_token" (
                  "id" INTEGER PRIMARY KEY AUTOINCREMENT,
                  "name" TEXT NOT NULL,
                  "token_hash" TEXT NOT NULL UNIQUE,
                  "scopes" TEXT NOT NULL DEFAULT 'read',
                  "is_active" INTEGER NOT NULL DEFAULT 1,
                  "last_used_at" DATETIME,
                  "created_at" DATETIME NOT NULL,
                  "expires_at" DATETIME
                )
            """)
            conn.commit()
            logger.info("api_token 表已创建")

    def create_api_token(
        self,
        name: str,
        token_hash: str,
        scopes: str = "read",
        expires_at: Optional[str] = None,
    ) -> int:
        """创建 API Token"""
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        conn = self.get_conn()
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO api_token (name, token_hash, scopes, is_active, created_at, expires_at) VALUES (?, ?, ?, 1, ?, ?)",
            (name, token_hash, scopes, now, expires_at),
        )
        conn.commit()
        return cur.lastrowid

    def get_api_tokens(self, page: int = 1, page_size: int = 20) -> Tuple[List[Dict[str, Any]], int]:
        """分页获取 API Token 列表，不返回 token_hash"""
        offset = (page - 1) * page_size
        conn = self.get_conn()
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM api_token")
        total = cur.fetchone()[0]
        cur.execute(
            "SELECT id, name, scopes, is_active, last_used_at, created_at, expires_at FROM api_token ORDER BY created_at DESC LIMIT ? OFFSET ?",
            (page_size, offset),
        )
        rows = cur.fetchall()
        return [dict(row) for row in rows], total

    def get_api_token_by_hash(self, token_hash: str) -> Optional[Dict[str, Any]]:
        """根据 token_hash 查找有效的 API Token"""
        conn = self.get_conn()
        cur = conn.cursor()
        cur.execute(
            "SELECT * FROM api_token WHERE token_hash = ? AND is_active = 1",
            (token_hash,),
        )
        row = cur.fetchone()
        if row is None:
            return None
        data = dict(row)
        # 检查是否过期
        if data.get("expires_at"):
            expires_at = data["expires_at"]
            if isinstance(expires_at, str):
                try:
                    expires_dt = datetime.strptime(expires_at, "%Y-%m-%d %H:%M:%S")
                    if expires_dt < datetime.now():
                        return None
                except ValueError:
                    pass
        return data

    def update_api_token_last_used(self, token_id: int) -> None:
        """更新 Token 最后使用时间"""
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        conn = self.get_conn()
        cur = conn.cursor()
        cur.execute("UPDATE api_token SET last_used_at = ? WHERE id = ?", (now, token_id))
        conn.commit()

    def update_api_token_status(self, token_id: int, is_active: bool) -> bool:
        """启用/禁用 API Token"""
        conn = self.get_conn()
        cur = conn.cursor()
        cur.execute("UPDATE api_token SET is_active = ? WHERE id = ?", (1 if is_active else 0, token_id))
        conn.commit()
        return cur.rowcount > 0

    def delete_api_token(self, token_id: int) -> bool:
        """硬删除 API Token"""
        conn = self.get_conn()
        cur = conn.cursor()
        cur.execute("DELETE FROM api_token WHERE id = ?", (token_id,))
        conn.commit()
        return cur.rowcount > 0


db = Database()

init_db = db.init_db
insert_download_task = db.insert_download_task
insert_file_task = db.insert_file_task
get_download_tasks = db.get_download_tasks
get_download_task_by_id = db.get_download_task_by_id
get_active_tasks = db.get_active_tasks
update_task_status = db.update_task_status
get_file_tasks = db.get_file_tasks
replace_file_tasks = db.replace_file_tasks
update_file_task_status = db.update_file_task_status
update_file_task_source_path = db.update_file_task_source_path
update_download_task_source_path = db.update_download_task_source_path
update_download_task_name_and_status = db.update_download_task_name_and_status
update_file_tasks_by_download_task_id = db.update_file_tasks_by_download_task_id

insert_notification = db.insert_notification
get_notifications = db.get_notifications
mark_notification_read = db.mark_notification_read
mark_all_notifications_read = db.mark_all_notifications_read
get_unread_count = db.get_unread_count
delete_notification = db.delete_notification

ensure_api_token_table = db.ensure_api_token_table
create_api_token = db.create_api_token
get_api_tokens = db.get_api_tokens
get_api_token_by_hash = db.get_api_token_by_hash
update_api_token_last_used = db.update_api_token_last_used
update_api_token_status = db.update_api_token_status
delete_api_token = db.delete_api_token

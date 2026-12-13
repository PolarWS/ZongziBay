import copy
import logging
import os

import yaml
from typing import Any, Dict

from app.core.password_hash import is_password_hash

logger = logging.getLogger(__name__)


# SQLite 文件名固定，与 config.yml 同目录；不写进 YAML
DATABASE_SQLITE_FILENAME = "ZongziBay.db"


def _deep_merge_default(default: Dict, user: Dict) -> Dict:
    """
    以默认配置为基底，用用户配置覆盖；用户没有的键从默认补全。
    用于启动时检测完整性（每次更新可能新增或删除配置项）。
    """
    result = copy.deepcopy(default)
    for key, user_value in user.items():
        if key not in result:
            result[key] = copy.deepcopy(user_value)
        elif isinstance(result[key], dict) and isinstance(user_value, dict):
            result[key] = _deep_merge_default(result[key], user_value)
        else:
            result[key] = copy.deepcopy(user_value)
    return result


class Config:
    """
    配置管理类（单例模式）
    从项目根目录 config.yml 加载并提供全局配置。
    启动时与默认配置合并，缺项补全；支持在设置页通过 API 读写配置文件。
    """
    _instance = None
    _config: Dict[str, Any] = {}
    _file_config: Dict[str, Any] = {}
    _config_path: str = ""

    def __new__(cls):
        """实现单例，确保全局只有一个配置实例"""
        if cls._instance is None:
            cls._instance = super(Config, cls).__new__(cls)
            cls._instance._load_config()
        return cls._instance

    def _deep_update(self, base_dict: Dict, update_dict: Dict) -> Dict:
        """递归合并两个字典，用于配置覆盖"""
        for key, value in update_dict.items():
            if isinstance(value, dict) and key in base_dict and isinstance(base_dict[key], dict):
                self._deep_update(base_dict[key], value)
            else:
                base_dict[key] = value
        return base_dict

    def _upgrade_security_password_if_needed(self, cfg: Dict[str, Any]) -> bool:
        """
        若 security.password 为明文，则自动升级为 bcrypt(SHA-256(明文)) 哈希。
        与前端 SHA-256 + bcrypt 双重哈希流程保持一致。
        返回是否发生了升级。
        """
        if not isinstance(cfg, dict):
            return False
        security = cfg.get("security")
        if not isinstance(security, dict):
            return False
        password = security.get("password")
        if not isinstance(password, str) or not password.strip():
            return False
        # 识别已哈希的密码（旧版 PBKDF2 和新版 bcrypt），避免重复加密
        if is_password_hash(password) or password.startswith("$2b$") or password.startswith("$2a$"):
            return False

        try:
            import bcrypt as _bcrypt
            import hashlib as _hashlib
            sha256_hex = _hashlib.sha256(password.encode("utf-8")).hexdigest()
            hashed = _bcrypt.hashpw(sha256_hex.encode("utf-8")[:72], _bcrypt.gensalt(rounds=12)).decode("utf-8")
            security["password"] = hashed
            logger.info("检测到明文 security.password，已自动升级为 bcrypt(SHA-256(明文)) 哈希")
            return True
        except Exception:
            logger.warning("明文密码自动升级失败", exc_info=True)
            return False

    def _load_default_config(self) -> Dict[str, Any]:
        """
        加载内置默认模板 app/resources/config_default.yml（用于完整性检测与补全），避免用户修改污染默认值。
        """
        app_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        default_path = os.path.join(app_dir, "resources", "config_default.yml")
        if not os.path.exists(default_path):
            logger.warning(f"默认配置文件未找到: {default_path}")
            return {}
        try:
            with open(default_path, "r", encoding="utf-8") as f:
                return yaml.safe_load(f) or {}
        except Exception as e:
            logger.error(f"加载默认配置失败: {e}")
            return {}

    def _override_from_env(self, config: Dict, prefix: str = "ZONGZI", parent_key: str = ""):
        """
        递归检查环境变量并覆盖配置
        命名规则: ZONGZI_SECTION_KEY，如 security.password -> ZONGZI_SECURITY_PASSWORD
        """
        for key, value in config.items():
            current_key = f"{parent_key}_{key}" if parent_key else key
            current_key_upper = current_key.upper()

            if isinstance(value, dict):
                self._override_from_env(value, prefix, current_key_upper)
            else:
                env_var_name = f"{prefix}_{current_key_upper}"
                env_value = os.getenv(env_var_name)

                if env_value is not None:
                    if isinstance(value, bool):
                        if env_value.lower() in ('true', '1', 'yes', 'on'):
                            config[key] = True
                        elif env_value.lower() in ('false', '0', 'no', 'off'):
                            config[key] = False
                    elif isinstance(value, int):
                        try:
                            config[key] = int(env_value)
                        except ValueError:
                            config[key] = env_value
                    else:
                        config[key] = env_value
                    logger.debug("配置项已从环境变量读取 variable=%r", env_var_name)

    def _all_keys_set(self, d: Dict, prefix: str = "") -> set:
        """递归收集所有叶子键路径（点号分隔），用于检测缺项"""
        out = set()
        for k, v in d.items():
            path = f"{prefix}.{k}" if prefix else k
            if isinstance(v, dict):
                out.update(self._all_keys_set(v, path))
            else:
                out.add(path)
        return out

    def _load_config(self):
        """
        加载配置文件
        1. 加载默认 app/resources/config_default.yml，与用户 config 做完整性合并（缺项补全）
        2. 若有缺项或文件不存在，写回合并后的 config，保证结构完整
        3. 若存在 APP_ENV，则优先使用 config/config-{env}.yml 或 config-{env}.yml 作为主配置文件
        4. 从环境变量覆盖（支持 Docker 注入）
        """
        current_file = os.path.abspath(__file__)
        root_dir = os.path.dirname(os.path.dirname(os.path.dirname(current_file)))

        default_config = self._load_default_config()

        # 基础配置文件（无环境变量时）
        data_dir = os.environ.get("ZONGZIBAY_DATA_DIR", os.path.join(root_dir, "config"))
        docker_config_path = os.path.join(data_dir, "config.yml")
        root_config_path = os.path.join(root_dir, "config.yml")
        target_config_path = root_config_path
        if os.path.exists(docker_config_path):
            target_config_path = docker_config_path

        # 根据 APP_ENV 选择环境专用配置文件作为最终读写对象
        env = os.getenv("APP_ENV")
        if env:
            env_filename = f"config-{env}.yml"
            docker_env_path = os.path.join(data_dir, env_filename)
            root_env_path = os.path.join(root_dir, env_filename)
            if os.path.exists(docker_env_path):
                target_config_path = docker_env_path
            elif os.path.exists(root_env_path):
                target_config_path = root_env_path

        self._config_path = target_config_path
        user_config: Dict[str, Any] = {}
        if os.path.exists(target_config_path):
            try:
                with open(target_config_path, "r", encoding="utf-8") as f:
                    user_config = yaml.safe_load(f) or {}
                    logger.info(f"已加载基础配置: {target_config_path}")
            except Exception as e:
                mark = getattr(e, "problem_mark", None)
                logger.error("加载基础配置失败 path=%r error=%s line=%s", target_config_path,
                             type(e).__name__, mark.line + 1 if mark else None)
        else:
            logger.warning(f"基础配置文件未找到: {target_config_path}，将使用默认配置并创建文件")

        # 以默认配置为基底合并用户配置，缺项补全（每次更新可能新增或删除项）
        base_config = _deep_merge_default(default_config, user_config)
        default_keys = self._all_keys_set(default_config)
        user_keys = self._all_keys_set(user_config)
        missing = default_keys - user_keys
        password_upgraded = self._upgrade_security_password_if_needed(base_config)
        if missing or not os.path.exists(target_config_path) or password_upgraded:
            try:
                os.makedirs(os.path.dirname(target_config_path) or ".", exist_ok=True)
                with open(target_config_path, "w", encoding="utf-8") as f:
                    yaml.dump(base_config, f, allow_unicode=True, default_flow_style=False, sort_keys=False)
                if missing:
                    logger.info("已补全缺失配置项 count=%s", len(missing))
                    logger.debug("已补全的配置项 keys=%r", sorted(missing))
                elif password_upgraded:
                    logger.info("已将明文登录密码自动升级并写回配置文件")
                else:
                    logger.info(f"已创建配置文件: {target_config_path}")
            except Exception as e:
                logger.error(f"写入配置文件失败: {e}")

        base_config.pop("database", None)

        # 启动时自动将明文密码升级为 bcrypt 哈希
        self._migrate_password_if_needed(base_config, target_config_path)

        self._file_config = copy.deepcopy(base_config)
        self._override_from_env(base_config)
        # 环境变量注入的明文密码需做 SHA-256 → bcrypt 哈希（仅内存，不写回文件）
        self._hash_env_password_if_needed(base_config)
        self._config = base_config

    def _migrate_password_if_needed(self, base_config: dict, config_path: str) -> None:
        """如果配置中的密码是明文，先 SHA-256 再 bcrypt 哈希并写回配置文件。
        前端传输密码时已做 SHA-256 处理，此处确保 Docker 环境变量注入的明文密码
        也使用相同流程存储（bcrypt(SHA-256(raw))）。
        若为旧版 PBKDF2-SHA256 哈希（v1.0.0-rc.6 及之前版本），
        则无法在启动时自动升级（需要用户登录提供原始密码），仅记录日志提示。"""

        security = base_config.get("security") or {}
        pwd = security.get("password")
        if not pwd or not isinstance(pwd, str):
            return
        # 已经是 bcrypt 哈希，无需升级
        if pwd.startswith("$2b$") or pwd.startswith("$2a$"):
            return
        # 旧版 PBKDF2 哈希：无法在启动时自动升级（需要原始密码），由登录接口触发升级
        if isinstance(pwd, str) and pwd.startswith("pbkdf2_sha256$"):
            logger.info("检测到旧版 PBKDF2-SHA256 密码哈希，将在用户下次登录时自动升级为 bcrypt")
            return
        try:
            import bcrypt
            import hashlib
            # 先 SHA-256（与前端保持一致），再 bcrypt（bcrypt 最多处理 72 字节）
            sha256_hex = hashlib.sha256(pwd.encode("utf-8")).hexdigest()
            hashed = bcrypt.hashpw(sha256_hex.encode("utf-8")[:72], bcrypt.gensalt(rounds=12)).decode("utf-8")
            security["password"] = hashed
            with open(config_path, "w", encoding="utf-8") as f:
                yaml.dump(base_config, f, allow_unicode=True, default_flow_style=False, sort_keys=False)
            logger.info("密码已自动升级为 SHA-256 → bcrypt 双重哈希")
        except Exception:
            logger.warning("密码哈希自动升级失败，将在下次登录时重试", exc_info=True)

    def _hash_env_password_if_needed(self, base_config: dict) -> None:
        """处理从环境变量（如 ZONGZI_SECURITY_PASSWORD）注入的明文密码。
        Docker 环境变量覆盖发生在 _migrate_password_if_needed 之后，
        此方法确保 env 注入的明文密码也经过 SHA-256 → bcrypt 双重哈希。
        仅修改内存中的配置，不写回文件（环境变量不在配置文件中）。"""
        security = base_config.get("security") or {}
        pwd = security.get("password")
        if not pwd or not isinstance(pwd, str):
            return
        # 已是哈希格式，无需处理
        if pwd.startswith("$2b$") or pwd.startswith("$2a$") or pwd.startswith("pbkdf2_sha256$"):
            return
        try:
            import bcrypt as _bcrypt
            import hashlib as _hashlib
            sha256_hex = _hashlib.sha256(pwd.encode("utf-8")).hexdigest()
            hashed = _bcrypt.hashpw(sha256_hex.encode("utf-8")[:72], _bcrypt.gensalt(rounds=12)).decode("utf-8")
            security["password"] = hashed
            logger.info("环境变量注入的明文密码已哈希（仅内存，不写回文件）")
        except Exception:
            logger.warning("环境变量密码哈希失败", exc_info=True)

    def get(self, key: str, default: Any = None) -> Any:
        """
        获取配置项，支持点号嵌套键，如 "security.username"
        """
        keys = key.split(".")
        value = self._config
        for k in keys:
            if isinstance(value, dict):
                value = value.get(k)
            else:
                return default
        return value if value is not None else default

    def get_database_file_path(self) -> str:
        """
        SQLite 绝对路径：与当前加载的 config.yml 同目录 + DATABASE_SQLITE_FILENAME。
        Docker 常见为 config/config.yml → config/ZongziBay.db。
        """
        name = DATABASE_SQLITE_FILENAME
        cfg_path = os.path.abspath(self._config_path)
        cfg_dir = os.path.dirname(cfg_path)
        if not cfg_dir:
            cfg_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        if os.path.isabs(name):
            return name
        return os.path.join(cfg_dir, name)

    def get_file_config(self) -> Dict[str, Any]:
        """返回当前文件中的配置（未叠加环境变量），供设置页展示与编辑"""
        out = copy.deepcopy(self._file_config)
        out.pop("database", None)
        return out

    def save_file_config(self, new_config: Dict[str, Any]) -> None:
        """将配置写入文件并重新加载（设置页保存时调用）；new_config 为完整配置对象"""
        new_config = copy.deepcopy(new_config)
        new_config.pop("database", None)
        self._upgrade_security_password_if_needed(new_config)
        self._file_config = new_config
        try:
            with open(self._config_path, "w", encoding="utf-8") as f:
                yaml.dump(self._file_config, f, allow_unicode=True, default_flow_style=False, sort_keys=False)
            runtime = copy.deepcopy(self._file_config)
            self._override_from_env(runtime)
            # 与 _load_config 保持一致：环境变量注入的明文密码同样要 SHA-256 → bcrypt。
            # 少了这一步，保存配置后内存里的 security.password 会退回环境变量的明文，
            # 而前端传输的是 SHA-256 值，verify_password 落到明文比对分支必然失败——
            # 表现为「用环境变量注入密码的 Docker 部署，初始化完成后登录不上」。
            self._hash_env_password_if_needed(runtime)
            self._config = runtime
            logger.debug("配置文件已保存 path=%r", self._config_path)
        except Exception as e:
            logger.error(f"保存配置失败: {e}")
            raise

    def reload(self) -> None:
        """重新从磁盘加载配置并应用环境变量（保存后由 save_file_config 内部更新，也可单独调用）"""
        self._file_config = {}
        self._config = {}
        self._load_config()


config = Config()

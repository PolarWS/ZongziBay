import json
import logging
import os
import tempfile
from dataclasses import asdict, dataclass, replace
from pathlib import Path

UPDATE_DIR_ENV = "ZONGZIBAY_UPDATE_DIR"
BUSY_PHASES = frozenset({"downloading", "verifying", "extracting", "restarting"})
RELEASE_SLOTS = ("release-a", "release-b")
logger = logging.getLogger(__name__)


def confirm_running_update(version: str) -> None:
    update_dir = os.environ.get(UPDATE_DIR_ENV)
    if not update_dir:
        return
    directory = Path(update_dir)
    state = UpdateState.read(directory)
    if state.phase == "restarting" and state.target_version == version:
        replace(state, phase="idle", message="更新完成，已运行新版本").write(directory)
        logger.info("在线更新完成 version=%s slot=%s", version, state.active_slot)


@dataclass(frozen=True)
class UpdateState:
    active_slot: str | None = None
    target_version: str | None = None
    phase: str = "idle"
    downloaded_bytes: int = 0
    total_bytes: int = 0
    message: str = ""
    previous_slot: str | None = None

    def next_slot(self) -> str:
        return RELEASE_SLOTS[1] if self.active_slot == RELEASE_SLOTS[0] else RELEASE_SLOTS[0]

    @classmethod
    def read(cls, directory: Path) -> "UpdateState":
        try:
            raw = json.loads((directory / "state.json").read_text(encoding="utf-8"))
        except FileNotFoundError:
            return cls()
        state = cls(**raw)
        if state.active_slot is not None and state.active_slot not in RELEASE_SLOTS:
            raise ValueError("Invalid active release slot")
        return state

    def write(self, directory: Path) -> None:
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=directory, delete=False) as file:
                temporary = Path(file.name)
                json.dump(asdict(self), file, ensure_ascii=False)
                file.flush()
                os.fsync(file.fileno())
            temporary.replace(directory / "state.json")
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)

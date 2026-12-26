"""
Crash-safe JSON persistence modeled after Onigiri's safe_storage.

Guarantees:
1. Atomic writes (write temp -> flush -> fsync -> rotate .bak -> os.replace).
2. .bak rotation never overwrites a valid backup with a corrupt primary file.
3. Throttled dated snapshots and an external mirror outside ``addons21``
   (``<Anki2>/lofimon_backups``) survive manual reinstalls.
4. Debounced ``schedule_write_json()`` coalesces rapid mutations and flushes on
   ``profile_will_close`` and ``sync_will_start``.
5. Resilient read fallback chain (pending -> primary -> .bak -> snapshots ->
   external mirror) with ``.corrupt`` quarantine and user notices.
"""

from __future__ import annotations

import copy
import json
import os
import re
import shutil
import threading
import time
import zipfile
from typing import Any, Callable, List, Optional, Tuple

_STATE_LOCK = threading.RLock()
_PENDING_WRITES: dict = {}
_SCHEDULED_PATHS: set = set()
_KNOWN_GOOD_STAT: dict = {}
_LAST_SNAPSHOT_TIME: dict = {}
_PENDING_NOTICES: List[str] = []
_CACHED_ANKI_BASE_DIR: Optional[str] = None

_DEFAULT_WRITE_DELAY_MS = 1200
_MAX_SNAPSHOTS = 5
_SNAPSHOT_INTERVAL_SEC = 60 * 60 * 12  # up to 2 dated snapshots per day per file

CRITICAL_PREFIXES = (
    "settings_",
    "focumon_cache_",
)


def addon_root() -> str:
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def user_files_dir() -> str:
    path = os.path.join(addon_root(), "user_files")
    try:
        os.makedirs(path, exist_ok=True)
    except OSError:
        pass
    return path


def anki_base_dir() -> str:
    """Return Anki2 base directory (parent of addons21), thread-safely."""
    global _CACHED_ANKI_BASE_DIR
    is_main = threading.current_thread() is threading.main_thread()
    if not is_main and _CACHED_ANKI_BASE_DIR and os.path.isdir(_CACHED_ANKI_BASE_DIR):
        return _CACHED_ANKI_BASE_DIR
    if is_main:
        try:
            from aqt import mw

            base = getattr(getattr(mw, "pm", None), "base", None)
            if base and os.path.isdir(base):
                _CACHED_ANKI_BASE_DIR = base
                return base
        except Exception:
            pass
    return os.path.dirname(os.path.dirname(addon_root()))


def external_backup_dir() -> str:
    """Mirror directory outside addons21 so reinstalls cannot wipe saves."""
    path = os.path.join(anki_base_dir(), "lofimon_backups")
    try:
        os.makedirs(path, exist_ok=True)
    except OSError:
        pass
    return path


def _snapshot_dir() -> str:
    path = os.path.join(external_backup_dir(), "snapshots")
    try:
        os.makedirs(path, exist_ok=True)
    except OSError:
        pass
    return path


def _pending_key(path: str) -> str:
    return os.path.normcase(os.path.normpath(os.path.abspath(str(path))))


def _cleanup(path: str) -> None:
    try:
        if os.path.exists(path):
            os.remove(path)
    except OSError:
        pass


def _note(message: str) -> None:
    print(f"[Lofimon] storage: {message}")
    with _STATE_LOCK:
        if message not in _PENDING_NOTICES:
            _PENDING_NOTICES.append(message)


def take_notices() -> List[str]:
    with _STATE_LOCK:
        notices = list(_PENDING_NOTICES)
        _PENDING_NOTICES.clear()
        return notices


def _try_load(path: str) -> Tuple[Any, bool]:
    if not path or not os.path.exists(path):
        return None, False
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle), True
    except Exception:
        return None, False


def _is_critical(path: str) -> bool:
    name = os.path.basename(path)
    if name.endswith((".tmp", ".bak", ".corrupt", ".log")) or ".tmp" in name:
        return False
    if any(name.startswith(prefix) for prefix in CRITICAL_PREFIXES):
        return True
    try:
        rel = os.path.relpath(path, user_files_dir())
        if rel != os.pardir and not rel.startswith(os.pardir + os.sep):
            parts = rel.split(os.sep)
            return not any(p in {"__pycache__", "browser_profiles", "_cache"} for p in parts)
    except ValueError:
        pass
    return False


def _mirror_path_for(path: str) -> Optional[str]:
    root = user_files_dir()
    try:
        rel = os.path.relpath(path, root)
    except ValueError:
        return None
    if rel == os.pardir or rel.startswith(os.pardir + os.sep):
        return None
    return os.path.join(external_backup_dir(), "user_files", rel)


def _snapshots_for(path: str) -> List[str]:
    name = os.path.basename(path)
    directory = _snapshot_dir()
    try:
        entries = [
            os.path.join(directory, entry)
            for entry in os.listdir(directory)
            if entry.startswith(name + ".")
            and re.fullmatch(r"\d{8}_\d{6}\.json", entry[len(name) + 1 :])
        ]
    except OSError:
        return []
    return sorted(entries, key=os.path.getmtime, reverse=True)


def _snapshot(path: str) -> None:
    key = _pending_key(path)
    now = time.time()
    with _STATE_LOCK:
        last_snap = _LAST_SNAPSHOT_TIME.get(key)
    if last_snap is not None and (now - last_snap) < _SNAPSHOT_INTERVAL_SEC:
        return
    existing = _snapshots_for(path)
    if existing:
        try:
            mtime = os.path.getmtime(existing[0])
            if now - mtime < _SNAPSHOT_INTERVAL_SEC:
                with _STATE_LOCK:
                    _LAST_SNAPSHOT_TIME[key] = mtime
                return
        except OSError:
            pass
    stamp = time.strftime("%Y%m%d_%H%M%S")
    target = os.path.join(_snapshot_dir(), f"{os.path.basename(path)}.{stamp}.json")
    try:
        shutil.copy2(path, target)
        os.utime(target, None)
        with _STATE_LOCK:
            _LAST_SNAPSHOT_TIME[key] = now
    except OSError as exc:
        print(f"[Lofimon] could not snapshot {path}: {exc}")
        return
    for stale in _snapshots_for(path)[_MAX_SNAPSHOTS:]:
        _cleanup(stale)


def mirror_file(path: str) -> None:
    target = _mirror_path_for(path)
    if not target:
        return
    try:
        os.makedirs(os.path.dirname(target), exist_ok=True)
        tmp = f"{target}.tmp{os.getpid()}"
        shutil.copy2(path, tmp)
        os.replace(tmp, target)
    except OSError as exc:
        print(f"[Lofimon] could not mirror {path}: {exc}")


def _rotate_backup(path: str) -> None:
    try:
        st = os.stat(path)
    except OSError:
        return
    key = _pending_key(path)
    with _STATE_LOCK:
        known = _KNOWN_GOOD_STAT.get(key)
    if known != (st.st_mtime_ns, st.st_size):
        data, ok = _try_load(path)
        if not ok or data is None:
            return
    try:
        shutil.copy2(path, path + ".bak")
    except OSError as exc:
        print(f"[Lofimon] could not rotate backup for {path}: {exc}")


def atomic_write_json(path: str, data: Any, mirror: bool = True) -> bool:
    """Atomically write JSON with fsync, .bak rotation, snapshot, and external mirror."""
    directory = os.path.dirname(path)
    try:
        os.makedirs(directory, exist_ok=True)
    except OSError:
        pass

    tmp = f"{path}.tmp{os.getpid()}_{threading.get_ident()}"
    try:
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, ensure_ascii=False)
            handle.flush()
            os.fsync(handle.fileno())
    except Exception as exc:
        print(f"[Lofimon] failed writing {path}: {exc}")
        _cleanup(tmp)
        return False

    _rotate_backup(path)

    try:
        os.replace(tmp, path)
    except OSError as exc:
        print(f"[Lofimon] failed replacing {path}: {exc}")
        _cleanup(tmp)
        return False

    key = _pending_key(path)
    try:
        st = os.stat(path)
        with _STATE_LOCK:
            _KNOWN_GOOD_STAT[key] = (st.st_mtime_ns, st.st_size)
    except OSError:
        with _STATE_LOCK:
            _KNOWN_GOOD_STAT.pop(key, None)

    if not os.path.exists(path + ".bak"):
        try:
            shutil.copy2(path, path + ".bak")
        except OSError:
            pass

    if mirror and _is_critical(path):
        _snapshot(path)
        mirror_file(path)

    with _STATE_LOCK:
        _PENDING_WRITES.pop(key, None)
    return True


def schedule_write_json(path: str, data: Any, delay_ms: int = _DEFAULT_WRITE_DELAY_MS) -> bool:
    """Coalesce rapid writes in memory and flush atomically after ``delay_ms``."""
    try:
        snapshot = json.loads(json.dumps(data, ensure_ascii=False))
    except Exception:
        snapshot = copy.deepcopy(data)

    key = _pending_key(path)
    with _STATE_LOCK:
        _PENDING_WRITES[key] = (path, snapshot)
        if key in _SCHEDULED_PATHS:
            return True
        _SCHEDULED_PATHS.add(key)

    def _run() -> None:
        with _STATE_LOCK:
            _SCHEDULED_PATHS.discard(key)
        flush_pending(path)

    try:
        from aqt import mw

        if mw is not None and getattr(mw, "progress", None) is not None:
            mw.progress.single_shot(int(delay_ms), _run, False)
            return True
    except Exception:
        pass

    with _STATE_LOCK:
        _SCHEDULED_PATHS.discard(key)
    return flush_pending(path)


def pending_payload(path: str) -> Any:
    with _STATE_LOCK:
        entry = _PENDING_WRITES.get(_pending_key(path))
        return entry[1] if entry is not None else None


def flush_pending(path: Optional[str] = None) -> bool:
    with _STATE_LOCK:
        keys = [_pending_key(path)] if path is not None else list(_PENDING_WRITES.keys())
    ok = True
    for key in keys:
        with _STATE_LOCK:
            entry = _PENDING_WRITES.get(key)
        if entry is None:
            continue
        target, data = entry
        if not atomic_write_json(target, data):
            ok = False
    return ok


def recovery_candidates(path: str) -> List[Tuple[str, str]]:
    candidates: List[Tuple[str, str]] = [(path + ".bak", "backup file")]
    candidates.extend((snap, "dated snapshot") for snap in _snapshots_for(path))
    mirrored = _mirror_path_for(path)
    if mirrored:
        candidates.append((mirrored, "external backup"))

    def _mtime(item: Tuple[str, str]) -> int:
        try:
            return os.stat(item[0]).st_mtime_ns
        except OSError:
            return -1

    return sorted(candidates, key=_mtime, reverse=True)


def _quarantine(path: str) -> None:
    try:
        shutil.copy2(path, path + ".corrupt")
    except OSError:
        pass


def _repair(path: str, source: str) -> None:
    if source == path:
        return
    try:
        if os.path.exists(path):
            shutil.copy2(path, path + ".corrupt")
        shutil.copy2(source, path)
    except OSError as exc:
        print(f"[Lofimon] could not repair {path}: {exc}")


def read_json(
    path: str,
    default: Any = None,
    label: Optional[str] = None,
    validator: Optional[Callable[[Any], bool]] = None,
) -> Any:
    """Load JSON with pending-write preference and full recovery fallback chain."""
    label = label or os.path.basename(path)
    if validator is None and isinstance(default, (dict, list)):
        expected = type(default)
        validator = lambda v: isinstance(v, expected)

    def _valid(value: Any) -> bool:
        try:
            return validator(value) if validator else True
        except Exception:
            return False

    queued = pending_payload(path)
    if queued is not None and _valid(queued):
        try:
            return json.loads(json.dumps(queued, ensure_ascii=False))
        except Exception:
            return copy.deepcopy(queued)

    data, ok = _try_load(path)
    if ok and _valid(data):
        return data

    for candidate, source in recovery_candidates(path):
        rec, rec_ok = _try_load(candidate)
        if not rec_ok or not _valid(rec):
            continue
        _note(f"{label} was unreadable; restored from {source}.")
        _repair(path, candidate)
        return rec

    if os.path.exists(path):
        _quarantine(path)
        _note(f"{label} was damaged and no backup matched; kept as .corrupt.")

    return copy.deepcopy(default) if default is not None else {}


def mirror_all() -> int:
    root = user_files_dir()
    copied = 0
    for current, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in {"__pycache__", "browser_profiles", "_cache"}]
        for name in files:
            src = os.path.join(current, name)
            if not _is_critical(src):
                continue
            if name.endswith(".json") and not _try_load(src)[1]:
                continue
            target = _mirror_path_for(src)
            if not target:
                continue
            try:
                os.makedirs(os.path.dirname(target), exist_ok=True)
                if os.path.isfile(target):
                    old_st, new_st = os.stat(target), os.stat(src)
                    if old_st.st_size == new_st.st_size and old_st.st_mtime_ns == new_st.st_mtime_ns:
                        continue
                tmp = f"{target}.tmp{os.getpid()}"
                shutil.copy2(src, tmp)
                os.replace(tmp, target)
                copied += 1
            except OSError:
                continue
    return copied


def restore_from_mirror() -> int:
    src_root = os.path.join(external_backup_dir(), "user_files")
    if not os.path.isdir(src_root):
        return 0
    restored = 0
    dst_root = user_files_dir()
    for current, _dirs, files in os.walk(src_root):
        for name in files:
            src = os.path.join(current, name)
            rel = os.path.relpath(src, src_root)
            dst = os.path.join(dst_root, rel)
            if os.path.exists(dst):
                continue
            try:
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copy2(src, dst)
                restored += 1
            except OSError:
                continue
    return restored


def create_backup_archive(label: str = "manual") -> Optional[str]:
    """Create a zip archive of user_files outside addons21."""
    stamp = time.strftime("%Y%m%d_%H%M%S")
    safe_label = re.sub(r"[^A-Za-z0-9_-]+", "_", label).strip("_") or "backup"
    target = os.path.join(external_backup_dir(), f"{safe_label}_{stamp}.zip")
    tmp = f"{target}.tmp"
    try:
        root = user_files_dir()
        with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for current, dirs, files in os.walk(root):
                dirs[:] = [d for d in dirs if d not in {"__pycache__", "browser_profiles", "_cache"}]
                for name in files:
                    if name.endswith((".tmp", ".log")) or ".tmp" in name:
                        continue
                    src = os.path.join(current, name)
                    archive.write(src, "user_files/" + os.path.relpath(src, root))
        os.replace(tmp, target)
        return target
    except Exception as exc:
        _cleanup(tmp)
        print(f"[Lofimon] backup archive failed: {exc}")
        return None


def backup_stats() -> dict:
    bdir = external_backup_dir()
    snap_dir = _snapshot_dir()
    try:
        snapshots = [f for f in os.listdir(snap_dir) if f.endswith(".json")]
    except OSError:
        snapshots = []
    try:
        archives = sorted(
            [f for f in os.listdir(bdir) if f.endswith(".zip")],
            reverse=True,
        )
    except OSError:
        archives = []
    return {
        "backup_dir": bdir,
        "snapshot_count": len(snapshots),
        "archives": archives[:10],
        "archive_count": len(archives),
    }

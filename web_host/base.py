"""Base interface shared by all cross-platform lightweight web host backends."""

from __future__ import annotations

from typing import Optional


class GameWindowHandle:
    """Common control surface for an embedded or lightweight game browser window."""

    backend_id: str = "base"
    backend_label: str = "Base"

    def __init__(
        self,
        game_id: str,
        title: str,
        url: str,
        *,
        always_on_top: bool = False,
        unload_on_hide: bool = True,
    ) -> None:
        self.game_id = game_id
        self.title = title
        self.url = url
        self.always_on_top = bool(always_on_top)
        self.unload_on_hide = bool(unload_on_hide)

    def show(self) -> None:
        raise NotImplementedError

    def hide(self) -> None:
        raise NotImplementedError

    def is_visible(self) -> bool:
        return False

    def navigate(self, url: str) -> None:
        self.url = url

    def reload(self) -> None:
        raise NotImplementedError

    def set_always_on_top(self, enabled: bool) -> None:
        self.always_on_top = bool(enabled)

    def set_unload_on_hide(self, enabled: bool) -> None:
        self.unload_on_hide = bool(enabled)

    def destroy(self) -> None:
        pass

    def status_summary(self) -> str:
        return f"{self.backend_label} ({self.backend_id})"


class BackendAvailability:
    def __init__(
        self,
        backend_id: str,
        label: str,
        available: bool,
        platform_match: bool,
        detail: str = "",
        path: Optional[str] = None,
    ) -> None:
        self.backend_id = backend_id
        self.label = label
        self.available = available
        self.platform_match = platform_match
        self.detail = detail
        self.path = path

    def to_dict(self) -> dict:
        return {
            "id": self.backend_id,
            "label": self.label,
            "available": self.available,
            "platform_match": self.platform_match,
            "detail": self.detail,
            "path": self.path or "",
        }

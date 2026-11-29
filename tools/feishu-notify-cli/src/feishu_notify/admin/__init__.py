"""Local web console for fnotify bridge (monitor + control)."""

from feishu_notify.admin.app import create_app

__all__ = ["create_app"]
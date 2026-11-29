from feishu_notify.monitor.launchd import (
    _parse_launchctl_print,
    admin_url,
    format_status_human,
    stack_report,
)


def test_parse_launchctl_running():
    assert _parse_launchctl_print("state = running\n") == "running"


def test_parse_launchctl_missing():
    assert _parse_launchctl_print("Could not find service") == "not_loaded"


def test_admin_url():
    assert admin_url(port=8787) == "http://127.0.0.1:8787/admin/"


def test_stack_report_shape():
    report = stack_report()
    assert report["stack"] == "fnotify-monitor"
    assert "services" in report
    assert len(report["services"]) == 2
    assert "hints" in report
    human = format_status_human(report)
    assert "飞书监控栈" in human
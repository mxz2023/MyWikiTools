import json

from feishu_notify.bridge import catchup, state
from feishu_notify.bridge.catchup import _has_conclusion_after, _is_ack_only, pending_user_events, run_catch_up


def test_is_ack_only():
    assert _is_ack_only("##### 已收到\n\n早上好", "早上好")
    assert not _is_ack_only("你好，今天天气不错", "早上好")


def test_has_conclusion_after_ack_only():
    user_id = "ou_u1"
    msgs = [
        {"message_id": "1", "msg_type": "text", "content": "早上好", "sender": {"sender_type": "user", "id": user_id}},
        {"message_id": "2", "msg_type": "post", "content": "##### 已收到\n\n早上好", "sender": {"sender_type": "app", "id": "app"}},
    ]
    assert not _has_conclusion_after(msgs, 0, user_id=user_id, user_content="早上好")


def test_progress_card_not_conclusion():
    user_id = "ou_u1"
    msgs = [
        {"message_id": "1", "msg_type": "text", "content": "下午好", "sender": {"sender_type": "user", "id": user_id}},
        {"message_id": "2", "msg_type": "post", "content": "##### 已收到\n\n下午好", "sender": {"sender_type": "app", "id": "app"}},
        {
            "message_id": "3",
            "msg_type": "interactive",
            "content": '<card title="Codex 工作中">\n**⏳ Codex 处理中',
            "sender": {"sender_type": "app", "id": "app"},
        },
    ]
    assert not _has_conclusion_after(msgs, 0, user_id=user_id, user_content="下午好")


def test_codex_reply_blue_card_not_counted_as_finished():
    user_id = "ou_u1"
    msgs = [
        {"message_id": "1", "msg_type": "text", "content": "晚安", "sender": {"sender_type": "user", "id": user_id}},
        {
            "message_id": "2",
            "msg_type": "interactive",
            "content": '{"header":{"template":"blue","title":{"content":"已收到「晚安」"}}}',
            "sender": {"sender_type": "app", "id": "app"},
        },
    ]
    assert not _has_conclusion_after(msgs, 0, user_id=user_id, user_content="晚安")


def test_codex_reply_red_failure_card_counts_as_handled():
    user_id = "ou_u1"
    msgs = [
        {"message_id": "1", "msg_type": "text", "content": "失败", "sender": {"sender_type": "user", "id": user_id}},
        {
            "message_id": "2",
            "msg_type": "interactive",
            "content": '{"header":{"template":"red","title":{"content":"已收到「失败」"}}}',
            "sender": {"sender_type": "app", "id": "app"},
        },
    ]
    assert _has_conclusion_after(msgs, 0, user_id=user_id, user_content="失败")


def test_codex_reply_finished_card_counts_as_handled():
    user_id = "ou_u1"
    msgs = [
        {"message_id": "1", "msg_type": "text", "content": "晚安", "sender": {"sender_type": "user", "id": user_id}},
        {
            "message_id": "2",
            "msg_type": "interactive",
            "content": '{"header":{"template":"green","title":"已收到「晚安」"}}\n---\n\n好梦',
            "sender": {"sender_type": "app", "id": "app"},
        },
    ]
    assert _has_conclusion_after(msgs, 0, user_id=user_id, user_content="晚安")


def test_has_conclusion_after_real_reply():
    user_id = "ou_u1"
    msgs = [
        {"message_id": "1", "msg_type": "text", "content": "你好", "sender": {"sender_type": "user", "id": user_id}},
        {"message_id": "2", "msg_type": "post", "content": "你好呀", "sender": {"sender_type": "app", "id": "app"}},
    ]
    assert _has_conclusion_after(msgs, 0, user_id=user_id, user_content="你好")


def _user_cfg(user_id):
    return {"routes": {"dm_self": {"user_id": user_id, "chat_id": "oc_1"}}}


def test_pending_replays_post_message_by_its_text(monkeypatch, tmp_path):
    monkeypatch.setattr(state, "state_path", lambda: tmp_path / "dispatched_messages.json")
    user_id = "ou_u1"
    raw = json.dumps(
        {"title": "", "content": [[{"tag": "text", "text": "今晚吃什么"}]]},
        ensure_ascii=False,
    )
    monkeypatch.setattr(
        catchup,
        "_lark_list_messages",
        lambda **kwargs: [
            {
                "message_id": "om_post",
                "msg_type": "post",
                "content": raw,
                "chat_id": "oc_1",
                "sender": {"sender_type": "user", "id": user_id},
            }
        ],
    )
    events = pending_user_events(_user_cfg(user_id))
    assert [event["content"] for event in events] == ["今晚吃什么"]


def test_overlong_catchup_sends_one_notice_then_marks_dispatched(monkeypatch, tmp_path):
    monkeypatch.setattr(state, "state_path", lambda: tmp_path / "dispatched_messages.json")
    user_id = "ou_u1"
    monkeypatch.setattr(catchup, "load_config", lambda path=None: _user_cfg(user_id))
    monkeypatch.setattr(
        catchup,
        "_lark_list_messages",
        lambda **kwargs: [
            {
                "message_id": "om_long",
                "msg_type": "text",
                "content": "长" * 401,
                "sender": {"sender_type": "user", "id": user_id},
            }
        ],
    )
    sent = []

    def fake_send(envelope, **kwargs):
        sent.append(envelope)
        return {"ok": True, "message_id": "om_notice"}

    monkeypatch.setattr(catchup, "process_send", fake_send, raising=False)
    dispatched = []
    monkeypatch.setattr(
        catchup,
        "run_dispatch",
        lambda *args, **kwargs: dispatched.append(args),
    )
    run_catch_up(harness="codex", workspace=tmp_path, timeout_sec=5, notify=True)
    assert dispatched == []
    assert len(sent) == 1
    summary = sent[0]["payload"]["summary"]
    assert summary.strip()
    assert len(summary) < 400
    assert state.is_dispatched("om_long")
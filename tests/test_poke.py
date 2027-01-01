import asyncio
from unittest.mock import AsyncMock

import nonebot
import pytest
from nonebot.adapters.onebot.v11 import PokeNotifyEvent
from nonebot.adapters.onebot.v11.exception import ActionFailed, ApiNotAvailable


@pytest.fixture
def lab(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    try:
        nonebot.get_driver()
    except ValueError:
        nonebot.init()
    from nonebot_plugin_poke import config, poke_reply, poke_rule

    for key in ("poke_send_text", "poke_send_pic", "poke_send_acc"):
        monkeypatch.setattr(config, key, False)
    monkeypatch.setattr(config, "poke_send_poke", True)
    return config, poke_reply, poke_rule, AsyncMock(), AsyncMock()


def poke(group=None, user=42, target=10):
    return PokeNotifyEvent(
        time=1,
        self_id=10,
        post_type="notice",
        notice_type="notify",
        sub_type="poke",
        user_id=user,
        target_id=target,
        group_id=group,
    )


@pytest.mark.parametrize("group", [None, 123])
def test_send(lab, group):
    _, reply, _, bot, matcher = lab
    asyncio.run(reply(bot, poke(group), matcher))
    params = {"group_id": group} if group else {}
    bot.call_api.assert_awaited_once_with(
        "send_poke", user_id=42, target_id=42, **params
    )
    matcher.send.assert_not_called()


@pytest.mark.parametrize(
    "group, error", [(123, ActionFailed(retcode=1404)), (None, ApiNotAvailable())]
)
def test_fallback(lab, group, error):
    _, reply, _, bot, matcher = lab
    bot.call_api.side_effect = [error, None]
    asyncio.run(reply(bot, poke(group), matcher))
    assert bot.call_api.await_count == 2
    if group:
        bot.call_api.assert_awaited_with("group_poke", group_id=group, user_id=42)
    else:
        bot.call_api.assert_awaited_with("friend_poke", user_id=42)
    matcher.send.assert_not_called()


def test_failure(lab):
    config, reply, _, bot, matcher = lab
    config.poke_send_text = True
    bot.call_api.side_effect = ActionFailed(retcode=1400)
    asyncio.run(reply(bot, poke(123), matcher))
    bot.call_api.assert_awaited_once()
    matcher.send.assert_awaited_once()
    assert matcher.send.await_args.args[0]


def test_switches(lab, monkeypatch):
    config, reply, rule, bot, matcher = lab
    assert not asyncio.run(rule(poke(user=10)))
    assert not asyncio.run(rule(poke(target=15)))
    assert asyncio.run(rule(poke(123)))
    config.poke_send_poke = False
    asyncio.run(reply(bot, poke(), matcher))
    matcher.send.assert_not_called()
    config.poke_send_poke = True
    monkeypatch.setattr(config, "poke_legacy_segment", True)
    asyncio.run(reply(bot, poke(), matcher))
    bot.call_api.assert_not_called()
    assert matcher.send.await_args.args[0][0].type == "poke"


def test_group_limits(lab,monkeypatch):
    from nonebot_plugin_poke.config import ReplyOptions
    from nonebot_plugin_poke.matcher import policy
    cfg = lab[0]
    monkeypatch.setattr(cfg,"poke_groups",{"8":ReplyOptions(probability=0),"9":ReplyOptions(cooldown=5,text=True)})
    assert policy(poke(8)) is None
    assert policy(poke(9))["text"]
    assert policy(poke(9)) is None
    assert policy(poke(9,user=99))
    assert not policy(poke(10))["text"]

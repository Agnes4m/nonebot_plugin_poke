import random
import time
from pathlib import Path
from typing import Optional

from nonebot.adapters.onebot.v11 import Bot, PokeNotifyEvent
from nonebot.log import logger
from nonebot.matcher import Matcher

from .config import config
from .utils import PS


_deadlines = {}


def policy(event):
    override = config.poke_groups.get(str(event.group_id)) if event.group_id else None
    values = override.model_dump(exclude_none=True) if override else {}
    probability = values.get("probability",config.poke_probability)
    delay = values.get("cooldown",config.poke_cooldown)
    key = (event.self_id, event.group_id, event.user_id)
    now = time.monotonic()
    if _deadlines.get(key,0)>now or (probability<1 and random.random()>=probability):
        return None
    if delay:
        if len(_deadlines)>=1024:
            for old in [k for k,v in _deadlines.items() if v<=now]:
                del _deadlines[old]
        _deadlines[key]=now+delay
    return {k:values.get(k,getattr(config,"poke_send_"+k)) for k in ("pic","text","acc","poke")}


async def _send_pic_text(matcher: Matcher, options: dict) -> None:
    """发送图片和/或文本"""
    send_pic = options["pic"]
    send_text = options["text"]

    pic_path: Optional[Path] = None
    text: Optional[str] = None

    if send_pic:
        pic_path = await PS.pic_send()
    if send_text:
        text = await PS.text_send()

    await PS.pic_or_text(pic_path, text, matcher)


async def poke_reply(bot: Bot, event: PokeNotifyEvent, matcher: Matcher) -> None:
    """戳一戳回复主逻辑"""
    logger.debug(f"收到戳一戳事件，群号: {event.group_id}, 用户: {event.user_id}")

    options = policy(event)
    if options is None:
        return
    # 发送回戳
    if options["poke"]:
        try:
            await PS.poke_send(bot, event, matcher)
        except Exception as e:
            logger.warning(f"发送回戳失败: {e}")

    send_acc = options["acc"]
    send_pic_or_text = options["pic"] or options["text"]

    # 根据配置发送内容
    if send_acc and send_pic_or_text:
        # 随机选择发送语音或图文
        if random.random() > 0.5:
            try:
                await PS.acc_send(matcher)
            except Exception as e:
                logger.warning(f"发送语音失败，尝试发送图文: {e}")
                await _send_pic_text(matcher, options)
        else:
            await _send_pic_text(matcher, options)
    elif send_acc:
        # 只发送语音
        try:
            await PS.acc_send(matcher)
        except Exception as e:
            logger.warning(f"发送语音失败: {e}")
    elif send_pic_or_text:
        # 只发送图文
        await _send_pic_text(matcher, options)

# -*- coding: utf-8 -*-
"""鲸鱼娘 · 学习域 宠物日记（由 DomainService 组合；对外入口仍是 apply(op)）。"""
from __future__ import annotations

from domain.domain_common import *
from domain.domain_common import today_key as _common_today_key


def today_key():
    """兼容旧测试 monkeypatch domain_service.today_key：运行时优先走 domain_service 模块属性。"""
    import sys
    ds = sys.modules.get('domain.domain_service')
    return getattr(ds, 'today_key', _common_today_key)() if ds is not None else _common_today_key()


class DiaryOpsMixin:
    @staticmethod
    def _diary_clean_text(text):
        s = re.sub(r'【[^】]{0,12}】', '', str(text or ''))
        s = re.sub(r'https?://\S+', '', s)
        s = re.sub(r'\s+', ' ', s).strip()
        return s[:220]

    @staticmethod
    def _diary_is_command(text):
        t = re.sub(r'[\s，。！？、~～!?.]+', '', str(text or ''))
        if not t:
            return True
        if len(t) <= 4 and re.fullmatch(r'(你好|您好|在吗|在么|嗯+|哦+|好的?|行|可以|收到|谢谢|拜拜|晚安)', t):
            return True
        return bool(re.match(
            r'^(?:请|帮我|麻烦)?(?:用QQ|在QQ|给.{0,12}(?:发|发送)|发(?:个|条)?|发送|再试|你再试试|'
            r'总结今天|今日总结|今天总结|写日记|写个日记|睡前日记|今日日记|今天的日记|'
            r'添加待办|加个待办|完成待办|打卡|记一下|记住|删掉|删除)', t))

    @classmethod
    def diary_chat_lines(cls, messages, day=None):
        """只保留当天真实对话；工具回执/错误/纯指令不作为人格日记素材。"""
        out = []
        for m in messages or []:
            if not isinstance(m, dict):
                continue
            role = str(m.get('role') or m.get('from') or '').lower()
            if role in ('assistant', 'pet', 'whale'):
                role = 'pet'
            elif role in ('user', 'me', 'human'):
                role = 'user'
            else:
                continue
            at = m.get('at') or m.get('time') or m.get('created_at') or ''
            if day and isinstance(at, str) and len(at) >= 10 and at[:10].count('-') == 2:
                # JS toISOString 是 UTC；前端通常已按本地日过滤。这里只挡明显别的日期。
                if at[:10] < day:
                    continue
            text = cls._diary_clean_text(m.get('text') or m.get('content') or '')
            if not text or text.startswith('·') or text.startswith('{'):
                continue
            if cls._diary_is_command(text):
                # 指令可计入互动轮数，但不适合作为“他说过的心事”引用。
                out.append({'role': role, 'text': '', 'command': True})
                continue
            out.append({'role': role, 'text': text, 'command': False})
        return out[-100:]

    @staticmethod
    def _diary_moods(user_texts):
        joined = ' '.join(user_texts)
        pairs = [
            (r'累|疲惫|困|撑不住|没力气', '说过累或困'),
            (r'焦虑|烦|压力|崩|慌|担心|害怕', '流露过焦虑或压力'),
            (r'难过|伤心|委屈|哭|低落|emo', '有难过的时刻'),
            (r'开心|高兴|不错|爽|顺利|喜欢|太好了', '提到开心或顺利的事'),
            (r'生气|气死|讨厌|烦', '有点情绪'),
        ]
        out = []
        for pat, label in pairs:
            if re.search(pat, joined) and label not in out:
                out.append(label)
        return out[:2]

    def diary_facts(self, day=None, extra=None, messages=None):
        """汇总真实活动与对话线索；活动数据只作背景，人格日记以聊天为主。"""
        key = str(day or today_key())[:10]
        if parse_day(key) is None:
            key = today_key()
        report = self.day_report('day', key)
        completed, open_todos = [], []
        for t in self._todos():
            if not isinstance(t, dict):
                continue
            text = str(t.get('text') or '').strip()
            if not text:
                continue
            done_day = str(t.get('date') or '')[:10]
            done_at = t.get('doneAt') or t.get('done_at')
            if t.get('done') and done_at:
                try:
                    done_day = ymd(datetime.fromtimestamp(int(done_at) / 1000).date())
                except (TypeError, ValueError, OSError):
                    pass
            if t.get('done'):
                if done_day == key:
                    completed.append(text[:18])
            elif str(t.get('date') or '')[:10] <= key:
                open_todos.append(text[:18])

        checkins = []
        for task in self._list('checkin_tasks'):
            name = str(task.get('name') or '').strip()
            if name:
                checkins.append({'name': name[:18], 'done': bool((task.get('days') or {}).get(key))})
        ck_done = sum(1 for x in checkins if x['done'])
        row = report.get('days')[0] if report.get('days') else {}
        extra = extra if isinstance(extra, dict) else {}
        try:
            chat_count = max(0, int(extra.get('chat_count') or 0))
        except (TypeError, ValueError):
            chat_count = 0
        care_note = str(extra.get('care_note') or '').strip()[:60]
        chat_messages = messages if messages is not None else extra.get('messages')
        lines = self.diary_chat_lines(chat_messages, key)
        quoted = []
        user_texts = []
        for ln in lines:
            if ln.get('role') != 'user' or not ln.get('text'):
                continue
            txt = ln['text']
            user_texts.append(txt)
            if len(txt) >= 7 and re.search(r'我|今天|感觉|觉得|学|做|课|题|饭|睡|累|开心|难过|烦', txt):
                q = txt[:42]
                if q not in quoted:
                    quoted.append(q)
        moods = self._diary_moods(user_texts)
        substantive_user = [x for x in user_texts if len(x) >= 4]
        pet_count = sum(1 for x in lines if x.get('role') == 'pet')
        chat_count = max(chat_count, len([x for x in lines if x.get('text') or x.get('command')]))
        has_activity = bool(
            completed or open_todos or ck_done or checkins or
            report.get('focus_min') or report.get('class_min') or
            report.get('study_min') or report.get('play_min') or
            row.get('topics') or row.get('note')
        )
        has_chat = bool(substantive_user and (pet_count or len(substantive_user) >= 2)) or bool(care_note)
        return {
            'day': key,
            'user_name': str(extra.get('user_name') or extra.get('nickname') or '鱼汤')[:16],
            'completed': completed[:5],
            'completed_count': len(completed),
            'open_todos': open_todos[:5],
            'open_count': len(open_todos),
            'checkins': checkins[:8],
            'checkin_done': ck_done,
            'checkin_total': len(checkins),
            'class_min': int(report.get('class_min') or 0),
            'focus_min': int(report.get('focus_min') or 0),
            'study_min': int(report.get('study_min') or 0),
            'play_min': int(report.get('play_min') or 0),
            'total_min': int(report.get('total_min') or 0),
            'topics': list(row.get('topics') or [])[:5],
            'note': str(row.get('note') or ''),
            'chat_count': chat_count,
            'user_count': len(user_texts),
            'pet_count': pet_count,
            'quotes': quoted[:2],
            'moods': moods,
            'care_note': care_note,
            'has_activity': has_activity,
            'has_chat': has_chat,
            # 兼容旧测试/调用方：has_data 表示存在任意真实域数据。
            'has_data': has_activity or chat_count or care_note,
            'can_compose': has_chat,
        }

    @staticmethod
    def diary_compose(facts):
        """人格日记兜底：围绕真实对话和情绪线索，不把它写成任务完成报告。"""
        f = facts if isinstance(facts, dict) else {}
        if not f.get('can_compose'):
            return ''
        day = str(f.get('day') or today_key())[5:].replace('-', '月') + '日'
        name = str(f.get('user_name') or '鱼汤')
        n = int(f.get('chat_count') or 0)
        if n > 0:
            text = '%s夜里，我和%s说了约%d句话。' % (day, name, n)
        else:
            text = '%s夜里，我记着%s今天留下的一点心情。' % (day, name)

        quotes = [str(x) for x in (f.get('quotes') or []) if str(x).strip()]
        moods = [str(x) for x in (f.get('moods') or []) if str(x).strip()]
        if quotes:
            text += '他提到“%s”。' % quotes[0][:38]
        elif moods:
            text += '他%s。' % moods[0]
        elif str(f.get('care_note') or '').strip():
            text += str(f['care_note'])[:38] + '。'
        else:
            topics = [str(x) for x in (f.get('topics') or []) if str(x).strip()]
            if topics:
                text += '他今天还在忙%s。' % '、'.join(topics[:1])
            else:
                text += '这些对话里有他真实的一天。'

        if len(quotes) > 1 and len(text) < 82:
            text += '也说到“%s”。' % quotes[1][:28]
        if moods and quotes and len(text) < 92:
            text += '我留意到他%s。' % moods[0]
        if len(text) < 40:
            text += '我想好好记住这些细节，之后再主动问问他后来怎么样。'
        if len(text) > 120:
            text = text[:119].rstrip('；，、“') + '。'
        return text

    def _op_diary_save(self, op):
        day = str(op.get('day') or '')[:10]
        if parse_day(day) is None:
            day = today_key()
        # v222：人格日记与“总结今天”分离；v242 起直接存独立 diary 域，不再写进长期记忆。
        diary_key = 'pet-diary:' + day
        days = self._map('diary')
        old = days.get(day)
        if isinstance(old, dict):
            return {'ok': True, 'already': True, 'id': old.get('id'),
                    'diaryKey': diary_key,
                    'summary': '今天的睡前日记已经留过了',
                    'data': {'id': old.get('id'), 'diaryKey': diary_key, 'text': old.get('text')}}

        facts_in = op.get('facts') if isinstance(op.get('facts'), dict) else {}
        messages = op.get('messages') if isinstance(op.get('messages'), list) else op.get('chat')
        facts = self.diary_facts(day, facts_in, messages)
        text = str(op.get('text') or '').strip()
        # 模型稿必须落在约定长度；不合格时用真实聊天线索兜底，避免空泛长文或截断半句。
        if not (40 <= len(text) <= 120):
            text = self.diary_compose(facts)
        if not text or not facts.get('can_compose'):
            return {'ok': False, 'code': 'E_EMPTY_CHAT_DAY',
                    'err': '今天还没有足够的真实对话可写人格日记；事务总结请用“总结今天”'}

        rec = {
            'id': new_id('diary'), 'day': day, 'diaryKey': diary_key,
            'kind': 'companion', 'text': text, 'facts': facts,
            'at': datetime.now().isoformat(),
        }
        days[day] = rec
        saved = self.store.replace_domain('diary', days, source='learn_apply',
                                          action='diary_save', note=str(op.get('op_id') or '')[:40],
                                          bump=True)
        drev = self._saved_rev(saved, '日记')
        sync = {'domain': 'diary', 'items': days, 'rev': drev,
                'touched': [], 'kind': 'diary_save'}
        return {'ok': True, 'id': rec['id'], 'diaryKey': diary_key,
                'summary': text, 'data': {'id': rec['id'], 'text': text, 'facts': facts},
                'sync': sync}

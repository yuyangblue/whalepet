/* 纯函数层（v126）：不碰 DOM、不碰 DB、不碰 pywebview。
   页面上挂到 window.WP_PURE，Node 里 module.exports —— 同一份代码两边都能跑，
   单测直接拿它验意图判定、前台映射、编年史打分、版本比较。 */
(function (root, factory) {
  var m = factory();
  if (typeof module === 'object' && module.exports) module.exports = m;
  else root.WP_PURE = m;
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  /* 只有真要动手的话才进 Agent 循环。v242：补上“看看/查查/整理/画像/换装”等自然说法，
     否则会被纯流式闲聊接住，模型只能口头说“我去查一下”，没有工具循环下文。 */
  var TOOL_INTENT = /待办|任务|提醒|记下|记一下|记到|帮我记|打卡|打上卡?|帮我打卡|点一下卡|专注|倒数|日程|安排|课表|课程|有(?:什么|哪些)课|下一?节|加一条|加个|添加.{0,12}(?:任务|待办)|新建.{0,8}(?:任务|待办)|删掉|删了|改掉|换掉|搜一下|搜下|搜搜|搜索|搜一搜|查一下|查查|查下|帮我查|帮我看|帮我看看|帮我找|看一下|看下|找一下|找找|检查一下|检查下|读一下|读读|读给|念一遍|联网|查资料|写个|写一个|写进|写到|记进|笔记|打开|列一下|目录|文件|目标|进度|定个|每天早上|每天晚上|每周|几点|多久|多少分钟|多少小时|多少个|有哪些|都有哪些|什么时候|总结|整理|统计|记录|复盘|周报|错题|刷题|换装|换衣服|衣服|穿搭|配色|画像|印象|记忆|了解我|学习报告|学习情况|学了什么|学了多久|干了什么|做了什么|记得我|还记得|(?:今天|现在|接下来|等会|待会|今晚).{0,8}(?:做什么|干什么|干嘛|做点啥|干点啥)|还有什么没做|还有哪些没做|还有啥没做|还有什么要做/;

  /* v161：本地意图。先排否定和情绪，再认明确的读写动作；
     读写之外的复杂说法仍交给 wantsTools / 模型。 */
  /* v161 路由表：返回动作级的确定意图。
     ctx 可带 {snapshotFailed, selectedId, candidates, twoMatching}，
     用来区分「同名两条」「没选中」「读不到」这些只靠文字看不出的情况。 */
  function intentOf(text, ctx) {
    var t = String(text == null ? '' : text).replace(/\s+/g, '');
    var c = ctx || {};
    if (!t) return 'plain_chat';
    if (c.snapshotFailed) return 'read_unavailable';
    /* 只看不写，优先级最高 */
    if (/不用保存|别保存|不保存|不用记|先帮我看看|只是看看|只看看/.test(t)) return 'read_only';
    /* 否定与情绪：先接住人，不调工具 */
    if (/(不想|不用|不要|别).{0,10}(打卡|待办|安排|工具|记)/.test(t)) return 'plain_chat';
    if (/(好累|太累|累了|烦死|难受|陪我聊|聊两句|聊会儿|随便聊|夸夸我)/.test(t)) return 'plain_chat';
    if (/(复盘|总结|周报)/.test(t) && /(本周|这周|一周|一下|怎么样|进展)/.test(t)) return 'read_week';
    if (/(安排|排一下|排个).{0,8}(今晚|晚上)|今晚.{0,6}(安排|怎么排)/.test(t)) return 'plan_draft';
    if (/错题|出.{0,3}题|刷题/.test(t)) return 'read_mistakes';
    if (/下一?节|接下来.{0,4}课|什么课|哪节课/.test(t)) return 'read_next_course';
    if (/待办|任务清单/.test(t) && /(看|查|有什么|哪些|列出|多少)/.test(t)) return 'read_todos';
    if (/(今天|今日).{0,8}(做什么|干什么|干嘛|安排|有什么|要做什么)|今天该干什么/.test(t)) return 'read_today';
    /* 记为待办 / 提醒我（写草案，不直接落库） */
    if (/(记|加|写|存).{0,8}(待办|提醒)|提醒我|待办.{0,6}(加|记)/.test(t)) return 'propose_todo';
    /* 专注 */
    if (/(一起|陪我).{0,4}(写|做|学)|先做|开始.{0,8}(分钟|专注)|专注.{0,8}(分钟|开始)|写实验/.test(t)) {
      if (/刚才那(个|项)|就刚才/.test(t)) return 'propose_focus';
      if (c.selectedId) return 'propose_focus';
      if (/就它|就这个|它吧/.test(t)) return 'clarify_candidate';
      return 'select_then_propose_focus';
    }
    /* 改期 */
    if (/(移|改|推|挪|放).{0,8}(今天|明天|后天|下周|周[一二三四五六日天])/.test(t)) {
      if (/刚才那(个|项)/.test(t) || c.selectedId) return 'propose_reschedule';
      if (c.twoMatching || (c.candidates || 0) > 1) return 'clarify_candidate';
      return 'propose_reschedule';
    }
    if (/待办|任务清单|有什么要做|哪些要做/.test(t) && !/(放|改|移|推|挪)到/.test(t)) return 'read_todos';
    return wantsTools(t) ? 'propose_todo' : 'plain_chat';
  }
  function wantsTools(text) {
    return TOOL_INTENT.test(String(text == null ? '' : text));
  }

  /* v216：QQ/微信等插件动作必须进 Agent 循环。纯流式闲聊轮不带插件工具，
     还会注入“这一轮没有工具”，模型会把“帮我发 QQ”误拒成“我只能看不能发”。
     ctx.recent 传最近对话文本：用户常在 QQ 语境里只说“帮我发个消息”，
     句子本身不带 QQ 字样，需要结合上文判断。 */
  var PLUGIN_SEND_RE = /(发|发送|回|转告|告诉|留言|私聊|群发|通知).{0,16}(qq|QQ|群|消息|信息|微信|好友|他|她|他们|大家)|(qq|QQ|微信|群).{0,16}(发|回|告诉|留言|通知)|在.{0,8}群.{0,8}(说|发|回)|群里.{0,6}(说|发|回)|发个?消息|发消息/;
  var PLUGIN_READ_RE = /(qq|QQ|空间|qzone|空间动态|好友动态|好友.{0,10}(?:动态|近况|发了什么)|群|私聊|消息|好友列表|聊天记录|群成员)/;
  var PLUGIN_READ_ACT_RE = /(看|读|查|拉|最近|有哪些|列表|记录|动态|状态|在线|登录|启动|开着|开了|在跑|运行|连上|连接|通不通|cookie| Cookies)/;
  // v245：给 QQ 群免打扰/静音等群设置也是插件写操作，直接进带工具的 Agent，由模型判断并调用 qq_mute。
  var PLUGIN_SETTING_RE = /(?:群|QQ群|qq群|群聊|QQ|qq).{0,18}(?:免打扰|静音|不提醒|屏蔽|提醒设置|群设置)|(?:给|把|将|对).{0,12}(?:群|QQ群|qq群|群聊).{0,18}(?:免打扰|静音|屏蔽|不提醒|提醒)|(?:免打扰|静音).{0,10}(?:群|QQ群|qq群)/;
  var QQ_CTX_RE = /(qq|QQ|LLOneBot|LLBot|OneBot|群|私聊|空间|小号|协议端|Jowls|blue)/;
  var QQ_PENDING_CTX_RE = /(qq|QQ|LLOneBot|LLBot|OneBot|群|私聊|空间|小号|协议端|Jowls|blue|确认卡|授权卡|审批卡|允许|群名|代发|发消息|发一条|发到|发给|递出去|递了|弹卡|卡片)/;
  var GENERIC_SEND_RE = /(帮我|帮忙|能不能|可不可以|可以|给我|我想|要|去).{0,10}(发|回|告诉|转告|留言)|发个?消息|发消息|回他|回她|回一句|告诉他们|跟他们说/;
  // “发你好 / 回个好 / 再试试”这类省略宾语的承接句，只在最近确有 QQ 发送语境时升级。
  var SEND_FOLLOWUP_RE = /(再试|重试|再来一次|继续发|重新发|你再发|再发一次|^发(?!生|现|烧|呆|愁|火|脾|神|愣|慌|困|汗)[\s\S]{0,100}$|^回(?!来|去|家|到|忆|答的?怎么样)[\s\S]{0,100}$)/;
  // 快速闲聊轮没有真实工具返回，却声称“已递卡/已发出”时，必须带 Agent 工具重跑。
  var UNSUPPORTED_ACTION_CLAIM_RE = /(?:确认卡|授权卡|审批卡|卡片).{0,28}(?:弹|出来|弹出|点允许|点“允许”|点「允许」)|(?:弹|弹出|出现|看到|会有).{0,12}(?:确认卡|授权卡|审批卡|卡片)|点(?:一下)?允许|瞄一眼允许|允许就好|已(?:经)?(?:把|将)?[^。！？!?]{0,28}(?:递出|提交|发起|调用|发出|发送|发到)|递(?:出|过去|了一次|了)|这就(?:递|发|调|去帮你?(?:点|打|提交|发))|马上(?:递|发|弹)|我先(?:递|发)[^。！？]{0,16}(?:卡|消息|确认)/;
  // “你帮我打上 / 点上 / 完成”这类省略宾语的承接句，必须结合上一轮动作语境升级。
  var ACTION_CONTEXT_RE = /(打卡|签到|待办|任务|专注|倒计时|邮件|计划|学习|编程题|qq|QQ|群|消息|空间|确认卡|授权卡|审批卡)/;
  var ACTION_FOLLOWUP_RE = /(帮我|给我|顺便|这就|去)?(打上卡?|打个卡|点上|点一下|完成|搞定|提交|确认|允许|同意|执行|再试|重试|继续发|重新发)/;

  function pluginActionIntent(text, ctx) {
    var t = String(text == null ? '' : text).replace(/\s+/g, '');
    if (!t) return '';
    if (PLUGIN_SETTING_RE.test(t)) return 'plugin_setting';
    if (PLUGIN_SEND_RE.test(t)) return 'plugin_send';
    if (PLUGIN_READ_RE.test(t) && PLUGIN_READ_ACT_RE.test(t)) return 'plugin_read';
    var recent = ctx && ctx.recent ? String(ctx.recent) : '';
    if (recent && QQ_CTX_RE.test(recent) && GENERIC_SEND_RE.test(t)) return 'plugin_send_ctx';
    if (recent && QQ_PENDING_CTX_RE.test(recent) &&
        (GENERIC_SEND_RE.test(t) || SEND_FOLLOWUP_RE.test(t))) return 'plugin_send_followup';
    return '';
  }

  function unsupportedActionClaim(text) {
    return UNSUPPORTED_ACTION_CLAIM_RE.test(String(text == null ? '' : text));
  }

  // 弱模型在没有原生 tools 的快速轮里，可能把工具调用写成 <tool name="..."></tool>。
  // 这里只识别伪工具标签泄漏并触发 Agent 重跑，不把聊天正文中的解释示例当真；
  // v240：模型常把伪调用夹在一大段正文里（还带 JSON 参数），不再因为叙述长就漏掉。
  var TEXTUAL_TOOL_TAG_RE = /<(tool|tool_call|function_call)\b[^>]*\bname\s*=\s*["']([\w.-]+)["'][^>]*?(?:>[\s\S]*?<\/\1\s*>|\/>)/gi;
  function textualToolName(text) {
    var raw = String(text == null ? '' : text).trim();
    if (!raw || raw.indexOf('<') < 0) return '';
    if (/```|例如|比如|示例|语法|格式|标签|代码|参数怎么|调用方式/.test(raw)) return '';
    var s = raw;
    var tagRe = new RegExp(TEXTUAL_TOOL_TAG_RE.source, 'gi');
    var firstName = '';
    var stripped = s.replace(tagRe, function (all, tag, name) {
      if (!firstName && String(name || '').indexOf('_') > 0) firstName = name;
      return ' ';
    });
    if (!firstName) return '';
    var prose = stripped
      .replace(/```/g, '')
      .replace(/[\s，。！？、,.!?~～:：;；-]+/g, '');
    // 带 JSON/空对象参数体的标签，哪怕前后还有一段回答也算泄漏；
    // 只有纯空标签且上下文很长/有 Markdown 时才当成普通说明文本。
    var hasCallBody = /<(?:tool|tool_call|function_call)\b[^>]*\bname\s*=\s*["'][\w.-]+["'][^>]*>[\s\S]*?\{[\s\S]*?\}[\s\S]*?<\/(?:tool|tool_call|function_call)\s*>/i.test(raw);
    if (!hasCallBody && (prose.length > 40 || /[#*`]/.test(stripped))) return '';
    return firstName;
  }

  // 把识别出的伪工具标签从要显示的正文里删掉（保留前后叙述），解释性示例原样保留。
  function stripTextualToolCalls(text) {
    var raw = String(text == null ? '' : text);
    if (!textualToolName(raw)) return raw;
    var tagRe = new RegExp(TEXTUAL_TOOL_TAG_RE.source, 'gi');
    var out = raw.replace(tagRe, function () { return ''; })
      .replace(/[ \t]+\n/g, '\n')
      .replace(/\n{3,}/g, '\n\n')
      .replace(/[ \t]{2,}/g, ' ')
      .trim();
    return out;
  }

  function contextActionIntent(text, ctx) {
    var t = String(text == null ? '' : text).replace(/\s+/g, '');
    if (!t) return '';
    var recent = ctx && ctx.recent ? String(ctx.recent) : '';
    if (ACTION_FOLLOWUP_RE.test(t) && recent && ACTION_CONTEXT_RE.test(recent)) {
      return 'action_followup';
    }
    return '';
  }

  function pad2(n) { return String(n).padStart(2, '0'); }

  function contextAuthorityBlock(input) {
    input = input || {};
    var now = input.now instanceof Date && !isNaN(input.now.getTime()) ? input.now : new Date();
    var week = '日一二三四五六'.charAt(now.getDay());
    var stamp = now.getFullYear() + '-' + pad2(now.getMonth() + 1) + '-' + pad2(now.getDate())
      + ' 星期' + week + ' ' + pad2(now.getHours()) + ':' + pad2(now.getMinutes());
    var fmtItem = function (x) {
      if (x && typeof x === 'object') {
        var text = String(x.text || x.name || x.title || '').trim();
        var date = String(x.date || (x.at ? String(x.at).slice(0, 10) : '') || '').trim();
        return text ? (text + (date ? '（' + date.slice(5) + '）' : '')) : '';
      }
      return String(x == null ? '' : x).trim();
    };
    var todos = (Array.isArray(input.todos) ? input.todos : [])
      .filter(function (x) { return x && !x.done; })
      .map(fmtItem).filter(Boolean).slice(0, 20);
    var dues = (Array.isArray(input.dues) ? input.dues : [])
      .map(fmtItem).filter(Boolean).slice(0, 20);
    var checkins = (Array.isArray(input.checkins) ? input.checkins : [])
      .map(fmtItem).filter(Boolean).slice(0, 20);
    return [
      '[当前系统时间] ' + stamp,
      '[当前未完成待办·权威快照] ' + (todos.join('；') || '无'),
      '[倒数日·权威快照] ' + (dues.join('；') || '无'),
      '[打卡任务·权威快照] ' + (checkins.join('；') || '无'),
      '[事实优先级] 实时工具查询、以上当前快照和用户最新明确纠正高于旧聊天与前情摘要。摘要中的“明天/后天/还没考”等相对说法只代表摘要生成当时；若当前清单没有对应事项，或用户明确说已经结束/完成/取消，必须承认旧上下文过期，不得声称该事项仍在当前清单。'
    ].join('\n');
  }

  function friendlyNetworkError(msg) {
    var raw = String(msg == null ? '' : msg);
    if (/10061|积极拒绝|ConnectionRefusedError|Connection refused/i.test(raw)) {
      return '连接被拒绝（WinError 10061）：通常是本机代理（如 127.0.0.1:7897）没开、网络服务不可用，或桌宠本地后端刚退出。请先启动代理/恢复网络并确认鲸鱼娘仍在运行；请求内容没有丢，可稍后重试。原始错误：' + raw.slice(0, 220);
    }
    if (/timed out|timeout/i.test(raw)) {
      return '网络超时：接口或代理响应太慢，稍后重试；若一直出现请检查代理设置。原始错误：' + raw.slice(0, 220);
    }
    return raw;
  }

  function todoDoneDay(t) {
    t = t || {};
    const raw = t.doneAt || t.done_at;
    const n = Number(raw);
    if (raw && Number.isFinite(n) && n > 0) {
      const d = new Date(n);
      if (!isNaN(d.getTime())) {
        return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') +
          '-' + String(d.getDate()).padStart(2, '0');
      }
    }
    return String(t.date || String(t.at || '').slice(0, 10) || '');
  }

  // 只折叠“已完成且同名、同一完成日”的展示行；数据库仍保留每条 id/完成时间，不做合并删除。
  function groupDoneTodos(items) {
    const out = [];
    const groups = new Map();
    (Array.isArray(items) ? items : []).forEach(t => {
      if (!t || !t.done) {
        out.push({ type: 'single', key: 'a:' + (t && t.id), todo: t });
        return;
      }
      const text = String(t.text || '').replace(/\s+/g, '').trim().toLowerCase();
      const key = 'd:' + text + '|' + todoDoneDay(t);
      let g = groups.get(key);
      if (!g) {
        g = { type: 'doneGroup', key, text: String(t.text || ''), head: t, rest: [], count: 1 };
        groups.set(key, g);
        out.push(g);
      } else {
        g.rest.push(t);
        g.count += 1;
      }
    });
    return out;
  }

  // WebGL 提取出的 alpha 可能恒为 255，但透明清屏区的 RGB 通常仍是黑色。
  // 同时参考 alpha 与“和清屏底色的色差”，避免把角色头顶的大块空白当成命中区。
  function petPixelMask(rgba, w, h, gridN) {
    var N = Math.max(16, Math.min(128, Number(gridN) || 64));
    if (!rgba || !w || !h || rgba.length < w * h * 4) return null;
    var corners = [0, w - 1, (h - 1) * w, w * h - 1];
    var bg = [0, 0, 0];
    corners.forEach(function (ci) {
      var k = ci * 4;
      bg[0] += rgba[k] / corners.length;
      bg[1] += rgba[k + 1] / corners.length;
      bg[2] += rgba[k + 2] / corners.length;
    });
    function activeAt(x, y) {
      var k = (y * w + x) * 4;
      var r = rgba[k], g = rgba[k + 1], b = rgba[k + 2], a = rgba[k + 3];
      if (a <= 12) return false;
      var dr = r - bg[0], dg = g - bg[1], db = b - bg[2];
      // 这套 WebGL 可能把清屏区 alpha 也读成 255，因此不能只看 alpha；
      // 深色描边/发色只要略亮于纯黑即可，原生层还有小范围扩张补边。
      return (dr * dr + dg * dg + db * db) > 18 * 18 || Math.max(r, g, b) > 14;
    }
    var minX = w, minY = h, maxX = -1, maxY = -1, active = 0;
    for (var y = 0; y < h; y++) {
      for (var x = 0; x < w; x++) {
        if (activeAt(x, y)) {
          active++;
          if (x < minX) minX = x;
          if (x > maxX) maxX = x;
          if (y < minY) minY = y;
          if (y > maxY) maxY = y;
        }
      }
    }
    if (maxX < minX || maxY < minY) return { mode: 'empty', bbox: null, bits: [], w: N, h: N, coverage: 0 };
    var bw = maxX - minX + 1, bh = maxY - minY + 1;
    var bits = new Array(N * N).fill(0);
    for (var j = 0; j < N; j++) {
      for (var i = 0; i < N; i++) {
        var x0 = Math.floor(minX + i * bw / N), x1 = Math.max(x0 + 1, Math.floor(minX + (i + 1) * bw / N));
        var y0 = Math.floor(minY + j * bh / N), y1 = Math.max(y0 + 1, Math.floor(minY + (j + 1) * bh / N));
        var hit = 0, total = 0;
        for (var yy = y0; yy < Math.min(h, y1); yy += 2) {
          for (var xx = x0; xx < Math.min(w, x1); xx += 2) {
            total++;
            if (activeAt(xx, yy)) hit++;
          }
        }
        // 块覆盖率阈值低一点，保留发丝、尾巴和桌沿；真正的大空白块仍为 0。
        bits[j * N + i] = total && hit / total >= 0.16 ? 1 : 0;
      }
    }
    var coverage = active / (w * h);
    return {
      mode: coverage > 0.96 ? 'opaque-failed' : 'color',
      bbox: { x: minX / w, y: minY / h, w: bw / w, h: bh / h },
      bits: bits, w: N, h: N, coverage: coverage
    };
  }

  function hitRectVisible(rect, style, ancestors) {
    if (!rect || rect.width < 2 || rect.height < 2) return false;
    var cs = style || {};
    if (cs.display === 'none' || cs.visibility === 'hidden' || cs.visibility === 'collapse') return false;
    if (cs.pointerEvents === 'none') return false;
    var opacity = parseFloat(cs.opacity);
    if (isFinite(opacity) && opacity <= 0.03) return false;
    var list = ancestors || [];
    for (var i = 0; i < list.length; i++) {
      var acs = list[i] || {};
      if (acs.hidden || acs.display === 'none' || acs.visibility === 'hidden' || acs.visibility === 'collapse') return false;
      var aOpacity = parseFloat(acs.opacity);
      if (isFinite(aOpacity) && aOpacity <= 0.03) return false;
    }
    return true;
  }

  /* v218：学习自述 / 课表查询意图。用户常像“上午一个半、下午两个”这样报时长，
     或直接罗列学了什么，句子里没有“记录/工具”等动作词，旧路由会判成纯聊天，
     模型看不到 day_log/day_brief，就回“我没工具、先存着”。这里结合上文识别。 */
  var STUDY_TIME_UNIT = /(\d+|[一二两三四五六七八九十半]+)\s*(个?半小时|小时|分钟|分|h|min)/;
  var STUDY_DO_RE = /(学|学习|复习|预习|刷题|做题|写作业|作业|看课|听课|背单词|论文|实验|最短路|生成树|算法|离散|数据结构|概率论|计算方法|英语|单词|图论|邮件)/;
  var PLAY_DO_RE = /(玩|打游戏|游戏|开黑|刷视频|看剧|追剧|娱乐|摸鱼|放松|运动|打球|羽毛球|刷手机)/;
  var STUDY_PART_RE = /(上午|下午|晚上|今早|今晚|中午|今天)/;
  function studyLogIntent(text, ctx) {
    var t = String(text == null ? '' : text).replace(/\s+/g, '');
    if (!t) return '';
    var hasTime = STUDY_TIME_UNIT.test(t);
    if (/(学了|学习了|复习了|预习了|刷了|做了|看了|听了|背了|写了)/.test(t) &&
        (hasTime || STUDY_PART_RE.test(t) || STUDY_DO_RE.test(t))) return 'study_log';
    if (hasTime && (STUDY_DO_RE.test(t) || PLAY_DO_RE.test(t))) return 'study_time';
    if (/(玩了|娱乐|摸鱼|放松|运动|打球|刷视频|看剧).{0,14}(\d|[一二两三四五六七八九十半]|小时|分钟)/.test(t)) return 'play_time';
    if (STUDY_PART_RE.test(t) && /(刷题|复习|预习|作业|看课|听课|论文|实验|最短路|生成树|算法|离散|数据结构|概率论|计算方法|图论|背单词|邮件)/.test(t)) return 'study_topics';
    if (/(课表|今天有什么课|今天几节课|上多久课|上课时长|学习时长|学了多久|玩了多久|学习周报|这周学)/.test(t)) return 'study_read';
    var recent = ctx && ctx.recent ? String(ctx.recent) : '';
    if (recent && /(学习|自习|玩了|娱乐|时长|多少分钟|几个小时|学习时间|上课|学了什么|记录)/.test(recent) &&
        (STUDY_PART_RE.test(t) || hasTime || STUDY_DO_RE.test(t) || PLAY_DO_RE.test(t))) {
      return 'study_log_ctx';
    }
    return '';
  }

  /* v178：明确记忆请求先走本地，不依赖模型 Key。
     add=记住…，update=把…改成…，delete=忘掉…，ignore=不用记…。
     只认句首的动作，避免把转述或问句当成写入。 */
  function memoryIntentOf(text) {
    var t = String(text == null ? '' : text).replace(/\s+/g, ' ').trim();
    if (!t) return null;
    if (/^(不用记|别记|不要记|不用保存|别保存|先别记|忘了这条|忘掉这条)/.test(t)) return { action: 'ignore' };
    var up = /^把(.{1,40}?)(?:改成|改为|换成)(.{1,40})$/.exec(t);
    if (up) return { action: 'update', from: up[1].trim(), to: up[2].trim() };
    var del = /^(?:忘掉|忘了|删掉记忆|删掉)[：:，,\s]*(.+)$/.exec(t);
    if (del) return { action: 'delete', keyword: del[1].trim() };
    var add = /^(?:请|帮我|麻烦)?(?:记住|记一下|记下|记下来|帮我记住|别忘了)[：:，,\s]*(.+)$/.exec(t);
    if (add && add[1].trim()) return { action: 'add', text: add[1].trim() };
    return null;
  }

  /* v199 F6-3：摸头冷却状态机（纯函数，不碰 DOM/DB）。
     连摸 limit 次咬手并进 cooldownMs 冷却；冷却期内再摸只回「哼」，不发声、不计数。 */
  function patCooldown(state, now, opts) {
    opts = opts || {};
    var limit = Number(opts.limit || 5);
    var windowMs = Number(opts.windowMs || 3000);
    var cooldownMs = Number(opts.cooldownMs || 90000);
    var st = state || {};
    var cooldownUntil = Number(st.cooldownUntil || 0);
    if (Number(now) < cooldownUntil) {
      return { action: 'cooling', count: Number(st.count || 0), cooldownUntil: cooldownUntil,
               state: { count: Number(st.count || 0), cooldownUntil: cooldownUntil,
                        lastAt: Number(st.lastAt || 0) } };
    }
    var lastAt = Number(st.lastAt || 0);
    var count = (Number(now) - lastAt) > windowMs ? 1 : Number(st.count || 0) + 1;
    if (count >= limit) {
      var until = Number(now) + cooldownMs;
      return { action: 'bite', count: count, cooldownUntil: until,
               state: { count: count, cooldownUntil: until, lastAt: Number(now) } };
    }
    return { action: 'pat', count: count, cooldownUntil: 0,
             state: { count: count, cooldownUntil: 0, lastAt: Number(now) } };
  }

  /* v199a 课表空态主动提醒节奏（纯判定，不碰 DOM）。
     命中任一：课程 0 条 / 学期对不上 / 上次导入超 120 天。
     启动满 8 分钟且当天有过交互才出；每天最多 1 次；连拒 3 次静默 30 天。 */
  var DAY_MS = 86400000;
  var REMIND_BOOT_MS = 8 * 60000;
  var REMIND_MAX_AGE = 120 * DAY_MS;
  var REMIND_SILENT = 30 * DAY_MS;

  function _sameDay(a, b) {
    var d = new Date(a), e = new Date(b);
    return d.getFullYear() === e.getFullYear() && d.getMonth() === e.getMonth() && d.getDate() === e.getDate();
  }

  function courseReminder(s, now) {
    now = Number(now || Date.now());
    s = s || {};
    var bootAt = Number(s.bootAt || 0);
    if (bootAt && now - bootAt < REMIND_BOOT_MS) return { should: false, reason: 'too-early' };
    if (!s.interacted) return { should: false, reason: 'no-interact' };
    var lastRemind = Number(s.lastRemindAt || 0);
    if (lastRemind && _sameDay(lastRemind, now)) return { should: false, reason: 'already-today' };
    if (Number(s.dismissStreak || 0) >= 3) {
      var silentUntil = Number(s.dismissAt || 0) + REMIND_SILENT;
      if (now < silentUntil) return { should: false, reason: 'cooldown' };
    }
    var empty = Number(s.courseCount || 0) === 0;
    var staleTerm = s.termMatch === false;
    var old = Number(s.lastImportAt || 0) && now - Number(s.lastImportAt) > REMIND_MAX_AGE;
    if (!empty && !staleTerm && !old) return { should: false, reason: 'ok' };
    var reason = empty ? 'empty' : (staleTerm ? 'stale-term' : 'stale-old');
    var msg = staleTerm
      ? '学期换了，课表还是上学期的——要不要现在导一下？'
      : '课表还空着，我算不出你这周有什么课——要不要现在导一下？';
    return { should: true, reason: reason, msg: msg };
  }

  /* v199b 聊天内导入卡：把现有 9 个状态映射成卡片视图模型（不新增后端状态机）。 */
  function jwglCard(st) {
    st = st || {};
    var state = String(st.state || 'idle');
    var items = Number(st.items || 0);
    var term = String(st.term || '');
    var elapsed = String(st.elapsed || '');
    var map = {
      idle:    { title: '课表还空着', body: '点一下打开登录窗口，导完我就能帮你安排今晚。', action: 'open', btn: '打开登录窗口' },
      opening: { title: '正在打开登录窗口…', body: '稍等一下，窗口马上出来。', action: 'wait', btn: '转圈' },
      login:   { title: '在窗口里登录一次', body: '账号密码 / 短信 / 扫码都行，我在这儿等你。', action: 'wait', btn: '我在等你' },
      loading: { title: '登录好了', body: '正在打开「个人课表查询」…', action: 'none', btn: '' },
      query:   { title: '正在点查询等刷新', body: '弹了滑块请在窗口里拖；拖完点重新读取。', action: 'retry', btn: '我拖好了，重新读取' },
      reading: { title: '正在读这一页', body: elapsed ? ('已等 ' + elapsed) : '正在读取课表…', action: 'none', btn: '' },
      done:    { title: '读到 ' + items + ' 门课' + (term ? '（' + term + '）' : ''), body: '合并进来还是整份覆盖？', action: 'merge', btn: '合并 / 覆盖 / 取消' },
      error:   { title: '导入没成功', body: String(st.msg || '出了点状况'), action: 'retry', btn: '重试 / 打开窗口' }
    };
    var v = map[state] || map.idle;
    return Object.assign({ state: state, items: items, term: term, elapsed: elapsed }, v);
  }

  /* v199b 心跳兜底：窗口被关掉后状态会停在 login/opening；
     超过 30 秒 status.at 没变就转 error，提示再打开一次。 */
  function jwglHeartbeat(st, now) {
    st = st || {};
    now = Number(now || Date.now());
    var state = String(st.state || '');
    if (state !== 'login' && state !== 'opening') return { alive: true };
    // v238：后端曾把 at 写成 "HH:MM:SS"，Number(...) 是 NaN，兜底一直没生效。
    // 现在优先读数值时间戳 atMs；老数据/测试里的数字 at 仍兼容。
    var at = Number(st.atMs || 0);
    if (!at && typeof st.at === 'number') at = st.at;
    if (!at && typeof st.at === 'string' && /^\d+$/.test(st.at)) at = Number(st.at);
    if (at && now - at > 30000) return { alive: false, state: 'error', msg: '登录窗口关了，要再打开一次吗' };
    return { alive: true };
  }

  /* v200 QQ 只读巡检：指纹去重、水位兜底、三段分级（纯判定，不碰网络）。 */
  var QQ_URGENT_KW = ['作业', '截止', '组会', '明天', '交', '报告', '考试', '几点'];

  function qqFingerprint(m) {
    m = m || {};
    return String(m.msg_id != null ? m.msg_id : (m.id != null ? m.id : ''));
  }

  function qqWatermark(scanAt, now) {
    now = Number(now || Date.now());
    var v = Number(scanAt || 0);
    if (v > 0) return v;
    return now - 24 * 3600000;   // 水位丢失兜底：最近 24 小时，不重扫整月
  }

  function qqTriage(m) {
    m = m || {};
    var isPrivate = m.chat_type === 'private' || m.message_type === 'private' || m.sub_type === 'private';
    var mentioned = !!m.mentionMe || !!m.atMe;
    var text = String(m.text || '');
    var hasKw = QQ_URGENT_KW.some(function (k) { return text.indexOf(k) >= 0; });
    var hasQ = text.indexOf('？') >= 0 || text.indexOf('?') >= 0;
    if (isPrivate) return { tier: 'reply', reason: '私聊' };
    if (mentioned) return { tier: 'group-mention', reason: '群里被@' };
    if (hasKw || hasQ) return { tier: 'reply', reason: '关键词或问句' };
    return { tier: 'ignore', reason: '群闲聊' };
  }

  /* v205 学期精确比对：按当前日期推断「现在该是哪一学期」，再和教务读到的学期比。
     规则（保守，避免假期误报）：
       9 月起进入新学年第 1 学期；1 月仍算第 1 学期；
       2 月春季未开学，仍按上一秋；3–6 月为第 2 学期；
       7–8 月暑假不做学期判定（返回 null，交给「超 120 天未导入」兜底）。
     只在存储学期明确早于当前学期时判 stale；读到更新学期（提前导下学期）视为匹配。 */
  var TERM_HALF_MAP = { '一': 1, '二': 2, '三': 3, '1': 1, '2': 2, '3': 3 };

  function parseTerm(t) {
    if (!t) return null;
    var year = '', half = '';
    if (typeof t === 'object') {
      year = String(t.year || '');
      half = String(t.half || '');
    } else {
      var s = String(t);
      var ym = s.match(/(20\d{2})\s*[-–—]\s*(?:20\d{2})?/);
      var hm = s.match(/第?\s*([一二三1-3])\s*学期/);
      if (ym) year = ym[1];
      if (hm) half = hm[1];
    }
    var y = parseInt(year.slice(0, 4), 10);
    var h = TERM_HALF_MAP[half];
    if (!y || !h) return null;
    return { year: year, half: String(h), ord: y * 10 + h };
  }

  function expectedTerm(now) {
    var d = new Date(Number(now || Date.now()));
    var y = d.getFullYear(), m = d.getMonth() + 1;
    if (m >= 9) return { year: y + '-' + (y + 1), half: '1', ord: y * 10 + 1 };
    if (m === 1) return { year: (y - 1) + '-' + y, half: '1', ord: (y - 1) * 10 + 1 };
    if (m === 2) return { year: (y - 1) + '-' + y, half: '1', ord: (y - 1) * 10 + 1 };
    if (m >= 3 && m <= 6) return { year: (y - 1) + '-' + y, half: '2', ord: (y - 1) * 10 + 2 };
    return null; // 7–8 月暑假不判定
  }

  /* 返回 true=学期对得上；false=存储学期已过期；null=无法判定（不据此提醒）。 */
  function termMatch(stored, now) {
    var a = parseTerm(stored);
    var e = expectedTerm(now);
    if (!a || !e) return null;
    return a.ord >= e.ord;
  }

  /* v199 F5：工具意图标签。先粗分一类，供后端按标签裁剪工具子集；
     命中多类归 mixed（退回全量兜底），一类都不命中返回空串（纯聊天）。 */
  var TOOL_TAG_PATTERNS = {
    todo: /待办|任务清单|记一下|别忘了|提醒我|加一条|做完了|搞定|划掉|删掉待办|改成明天|挪到|改期|几件事|还有什么要做|要做什么/,
    focus: /专注|番茄|一起写|一起学|陪我学|写实验|开始.{0,6}分钟/,
    goal: /目标|进度|达成|刷完|flag/,
    mistake: /错题|刷题|这道题|复习题|小测/,
    week: /这周|本周|上周|复盘|周报/,
    checkin: /打卡/,
    memory: /长期记忆|记住我|偏好|习惯|我喜欢|我讨厌|记忆|画像|印象|了解我|日记/,
    file: /文件|笔记|打开文件|读一下文件|目录|pdf|word|excel|附件|文档|文件夹/,
    web: /搜|查资料|网页|链接|最新|新闻|搜一下|搜搜/,
    schedule: /定时|提醒规则|几点提醒我|每周提醒/,
    course: /课表|课程|组会|实验课|哪节课|有什么课|有哪些课|下一节|排课/
  };
  function toolIntentTag(text) {
    var t = String(text == null ? '' : text).replace(/\s+/g, ' ').trim();
    if (!t) return '';
    var tags = [];
    for (var k in TOOL_TAG_PATTERNS) {
      if (TOOL_TAG_PATTERNS[k].test(t)) tags.push(k);
    }
    if (!tags.length) return '';
    if (tags.length > 1) return 'mixed';
    return tags[0];
  }

  /* v199 F5：纯聊天那轮回出来后，检测模型是不是被「手上没工具」堵回去了。
     命中固定推脱句式就允许带工具重试一次（替换原回复，不追加第二条）。 */
  var REFUSE_PATTERNS = [
    /没有工具权限/, /手上没有工具/, /我改不了/, /自己去改一下/, /你自己去/,
    /我这边没法/, /我无法直接/, /不能直接帮你/, /没法直接操作/, /假装已经记/,
    // v216：QQ/微信代发被纯闲聊轮误拒的常见说法，命中后带工具升级到 Agent 重试
    /发不了/, /没法发/, /不能发(消息|出去|QQ|群)/, /只能收/, /只能看/,
    /没有(发送|发消息|发QQ|qq_send|px_qq_send)工具/, /复制过去发/, /你自己复制/, /自己敲一下/,
    // v218：学习记录/课表被纯闲聊轮堵回的说法，命中后带完整工具升级到 Agent
    /手上没工具/, /没有工具/, /没带工具/, /工具(用不了|不可用|不在)/, /加不进去/,
    /只能先存着/, /先存着/, /等能用了(再|给你补)/, /补进今天/, /读不到课表/, /看不见课表/,
    /看不到课表/, /无法(读取|获取|访问|看到).{0,8}(课表|数据|记录|工具)/, /没有(学习|记录|课表|day_log|day_brief)工具/
  ];
  /* v242：对齐 Hermes Agent 的 preamble-then-stop 处理。
     弱模型常只回一句“好的，我去查一下/让我看看”就结束，既没调用工具也没下文。
     识别这种“只承诺不动手”的短回复：流式轮升级到 Agent，Agent 轮则由后端续推重试。 */
  var TOOL_PROMISE_RE = /^(?:稍等(?:一下)?|等一下|等我(?:一下)?|(?:让我|那我|我)?(?:先|再|这就|马上)?(?:去|来)?(?:帮你|给你|为你|帮我|给我)?)?(?:我)?(?:先|再|这就|马上|去|来)?(?:帮你|给你|为你|帮我|给我)?(?:查|看看|看一下|看下|看一眼|搜|找|打开|读|翻|确认|核实|处理|整理|记录|记一下|记下|改|写|设置|安排|发|检查|调用|试)/;
  var TOOL_PROMISE_DONE_RE = /已经|查到了?|查过了?|看过了?|看完了?|搜到了?|找到了?|读完了?|确认了|结果是|显示|发现|完成了|搞定了|完毕|成功|没有找到|没找到|找不到|(?:查|看|搜|找|读|翻|试|检查|改|写|处理|确认|核实|记录|整理|发|安排|设置)(?:了|过|到|完|好|清楚|明白|妥)|完成/;
  var TOOL_PROMISE_CLARIFY_RE = /^(?:我)?确认(?:一下|下)(?:你|您|是不是|是否)/;
  var TOOL_PROMISE_WAIT_RE = /^(?:稍等(?:一下)?|等一下|等我(?:一下)?|马上回来|马上就好|马上来|很快|别急|一会儿|好了?告诉你|马上告诉你)$/;
  // v245：快速轮没工具时，模型会解释“我得切到工具模式，才能把设置写进去，我这就去试试”；
  // 这类不是给用户的答案，要当成工具交接信号，静默升级到 Agent 真调工具后再回复。
  var TOOL_PROMISE_META_RE = /(?:切(?:到|换到|去)|进入|转(?:到|入)|换到).{0,8}(?:工具|Agent|执行)(?:模式|轮)?|需要.{0,6}(?:工具|Agent)(?:模式|轮|协助|处理|才能|才可|才可以)|(?:工具模式|带工具).{0,8}(?:才能|才可|才可以|才能把)|才能.{0,12}(?:把.{0,10})?(?:设置|配置|修改|参数|权限|东西|这条).{0,8}(?:写进去|写进|改|加|设|保存)|写进去|我这就(?:去|来)?(?:试试|试一下|试看|处理|操作|设置|改|弄)/;
  function _promiseStripPunct(s) {
    return String(s == null ? '' : s).replace(/[\s，,。.!！、:：；;~～-]+/g, '');
  }
  function _promiseStripAck(s) {
    return String(s || '').replace(/^(?:好的?|好嘞|嗯+|行|可以|没问题|收到|明白)[，,。.!！、:：\s]*/, '');
  }
  function _promiseClause(s) {
    var p = _promiseStripAck(_promiseStripPunct(s));
    if (!p) return false;
    if (TOOL_PROMISE_CLARIFY_RE.test(p) || TOOL_PROMISE_DONE_RE.test(p)) return false;
    return TOOL_PROMISE_RE.test(p);
  }
  function looksLikeToolPromise(text) {
    var raw = String(text == null ? '' : text).trim();
    if (!raw) return false;
    var t = _promiseStripAck(_promiseStripPunct(raw));
    if (!t || t.length > 120) return false;
    if (TOOL_PROMISE_CLARIFY_RE.test(t) || TOOL_PROMISE_DONE_RE.test(t)) return false;
    if (TOOL_PROMISE_META_RE.test(raw)) return true;
    if (!TOOL_PROMISE_RE.test(t)) return false;
    // 多分句时，除了“承诺句”外如果还夹着正常结论（如“让我看看，你今天没课”），
    // 就说明模型已经给了结果，不按空承诺处理。
    var parts = raw.split(/[，,。；;！!？?\n]+/).map(function (x) { return x.trim(); })
      .filter(function (x) { return !!x; });
    if (parts.length <= 1) return true;
    for (var i = 0; i < parts.length; i++) {
      if (_promiseClause(parts[i])) continue;
      var cp = _promiseStripPunct(parts[i]);
      if (TOOL_PROMISE_WAIT_RE.test(cp)) continue;
      var c = _promiseStripAck(cp);
      if (!c) continue;
      return false;
    }
    return true;
  }
  function escalateOnReply(text) {
    var t = String(text == null ? '' : text);
    if (!t) return false;
    for (var i = 0; i < REFUSE_PATTERNS.length; i++) {
      if (REFUSE_PATTERNS[i].test(t)) return true;
    }
    return looksLikeToolPromise(t);
  }

  /* v199 F5：读类问句归类——代码层先跑对应本地读工具，把权威数字塞进上下文，
     模型只负责组织语言，不允许自己猜。返回空串表示不是读类问句。 */
  function readQueryTag(text) {
    var t = String(text == null ? '' : text).replace(/\s+/g, ' ').trim();
    if (!t) return '';
    if (/错题/.test(t)) return 'mistake_list';
    if (/这周|本周|上周|复盘|周报/.test(t)) return 'week_digest';
    if (/目标/.test(t)) return 'goal_list';
    if (/定时|提醒规则/.test(t)) return 'schedule_list';
    if (/记忆/.test(t)) return 'memory_list';
    if (/打卡/.test(t)) return 'checkin_list';
    if (/待办|几件事|还有什么|要做什么|今天安排|今天做什么|今天要做/.test(t)) return 'day_brief';
    return '';
  }


  var FG_SELF = '鲸鱼娘.exe';
  var FG_RULES = [
    ['写代码', ['code.exe', 'cursor.exe', 'pycharm64.exe', 'idea64.exe', 'clion64.exe',
      'rider64.exe', 'devenv.exe', 'sublime_text.exe', 'notepad++.exe', 'studio64.exe',
      'vscodium.exe', 'goland64.exe', 'webstorm64.exe']],
    ['刷浏览器', ['chrome.exe', 'msedge.exe', 'firefox.exe', 'brave.exe', 'opera.exe',
      'vivaldi.exe', '360se.exe', 'qqbrowser.exe']],
    ['敲命令行', ['windowsterminal.exe', 'wt.exe', 'cmd.exe', 'powershell.exe', 'pwsh.exe',
      'conhost.exe', 'mintty.exe', 'putty.exe']],
    ['学习', ['obsidian.exe', 'typora.exe', 'zotero.exe', 'anki.exe', 'notion.exe',
      'joplin.exe', 'xmind.exe', 'acrord32.exe', 'acrobat.exe', 'sumatrapdf.exe']],
    ['写文档', ['winword.exe', 'excel.exe', 'powerpnt.exe', 'wps.exe', 'et.exe', 'wpp.exe',
      'onenote.exe', 'pdfelement.exe']],
    ['聊天', ['wechat.exe', 'weixin.exe', 'qq.exe', 'telegram.exe', 'discord.exe',
      'feishu.exe', 'lark.exe', 'dingtalk.exe', 'wxwork.exe']],
    ['看视频听歌', ['potplayermini64.exe', 'potplayermini.exe', 'vlc.exe', 'mpc-hc64.exe',
      'bilibili.exe', 'cloudmusic.exe', 'qqmusic.exe', 'spotify.exe', 'foobar2000.exe']],
    ['打游戏', ['steam.exe', 'steamwebhelper.exe', 'epicgameslauncher.exe', 'battle.net.exe',
      'genshinimpact.exe', 'yuanshen.exe', 'starrail.exe', 'cs2.exe', 'valorant-win64-shipping.exe',
      'league of legends.exe', 'dota2.exe', 'overwatch.exe', 'r5apex.exe', 'eldenring.exe',
      'hades.exe', 'terraria.exe', 'dontstarve_steam.exe']]
  ];
  var FUN_KINDS = ['打游戏', '看视频听歌'];

  function fgKindOf(exe) {
    var e = String(exe == null ? '' : exe).toLowerCase();
    if (!e) return '';
    if (e === FG_SELF) return '桌宠自己';
    for (var i = 0; i < FG_RULES.length; i++) {
      if (FG_RULES[i][1].indexOf(e) >= 0) return FG_RULES[i][0];
    }
    return '';
  }

  function isFun(kind) { return FUN_KINDS.indexOf(String(kind || '')) >= 0; }

  /* 中文 bigram 打分：编年史召回用，够用且不依赖分词 */
  function bigrams(q) {
    var s = String(q == null ? '' : q).replace(/\s+/g, '');
    var out = [];
    for (var i = 0; i < s.length - 1; i++) out.push(s.slice(i, i + 2));
    return out;
  }

  function scoreLines(query, lines) {
    var list = lines || [];
    var q = String(query == null ? '' : query).replace(/\s+/g, '');
    if (!q) return [];
    var grams = bigrams(q);
    if (!grams.length) grams = [q];            // 单字查询：直接按子串算，别一律返回空
    var out = [];
    for (var i = 0; i < list.length; i++) {
      var line = String(list[i] == null ? '' : list[i]);
      var s = 0;
      for (var k = 0; k < grams.length; k++) if (line.indexOf(grams[k]) >= 0) s += 1;
      if (s > 0) out.push({ line: line, s: s, i: i });
    }
    out.sort(function (a, b) { return b.s - a.s || b.i - a.i; });
    return out;
  }

  function recallLines(query, lines, n) {
    var list = lines || [];
    if (!list.length) return [];
    var q = String(query == null ? '' : query).replace(/\s+/g, '');
    if (!q) return list.slice(-1);
    return scoreLines(q, list).slice(0, n || 2).map(function (x) { return x.line; });
  }

  /* 版本号比较：v125 / V125 / 1.2.3 都按数字段比，缺位算 0 */
  function vtuple(v) {
    var m = String(v == null ? '' : v).match(/\d+/g) || [];
    return m.slice(0, 3).map(function (x) { return parseInt(x, 10); });
  }
  function cmpVer(a, b) {
    var x = vtuple(a), y = vtuple(b);
    for (var i = 0; i < 3; i++) {
      var p = x[i] || 0, q = y[i] || 0;
      if (p !== q) return p > q ? 1 : -1;
    }
    return 0;
  }
  function isNewer(remote, cur) { return cmpVer(remote, cur) > 0; }

  function trimText(s, n) {
    var t = String(s == null ? '' : s).replace(/\s+/g, ' ').trim();
    var k = n || 26;
    return t.length > k ? t.slice(0, k) : t;
  }

  function fmtSize(bytes) {
    var n = Number(bytes) || 0;
    if (n <= 0) return '—';
    if (n < 1024) return n + ' B';
    if (n < 1024 * 1024) return (n / 1024).toFixed(0) + ' KB';
    return (n / 1024 / 1024).toFixed(1) + ' MB';
  }

  /* 断网也能自己说一句：不猜、不编，只把今天还欠着的事摊开。
     输入全是本地已经有的状态（待办/课表/倒数日/专注/打卡），
     输出压在一句半以内，给「模型没回话」兜底用。 */
  function offlineBrief(ctx) {
    var c = ctx || {}, now = c.now || {};
    var today = String(now.date || ''), hm = String(now.hm || '23:59');
    var pend = (c.todos || []).filter(function (t) {
      return t && !t.done && (!t.date || String(t.date) <= today);
    });
    var names = pend.slice(0, 2).map(function (t) { return trimText(t.text, 8); }).filter(Boolean);
    var best = null;
    (c.courses || []).forEach(function (x) {
      if (!x || !x.start || Number(x.day) !== Number(now.dow)) return;
      if (String(x.start) < hm) return;
      if (!best || String(x.start) < String(best.start)) best = x;
    });
    var due = (c.dues || []).filter(function (d) {
      return d && d.date && String(d.date) <= String(now.tomorrow || today);
    });
    var parts = [];
    if (pend.length) {
      parts.push('还剩 ' + pend.length + ' 件' + (names.length ? '（' + names.join('、') + '）' : ''));
    }
    if (due.length) parts.push(trimText(due[0].name || '', 8) + ' 快到了');
    if (best) parts.push(String(best.start) + ' 有' + trimText(best.name || '', 10));
    if (!parts.length) {
      if (Number(c.focusMin) > 0) parts.push('专心了 ' + Number(c.focusMin) + ' 分钟，别的没欠');
      else parts.push('今天没欠什么');
    }
    if (Number(c.ckTotal) > 0) parts.push('打卡 ' + (Number(c.ckDone) || 0) + '/' + Number(c.ckTotal));
    /* 一句半以内：装不下的整段丢掉，别把「打卡 1/」这种半截话留在外面 */
    var out = '';
    parts.forEach(function (p) {
      var next = out ? out + '，' + p : p;
      if (next.length <= 46) out = next;
    });
    return out || String(parts[0] || '').slice(0, 45);
  }

  /* v151：把「今晚怎么排」算出来——纯函数，不碰模型也不写数据。
     输入今天的课表、还没做的待办、快到的截止；输出几个 45 分钟的学习块，
     撞上上课就往后挪，装不下就少排几块，绝不硬塞。确认前只是草案。 */
  function planEvening(ctx) {
    var c = ctx || {}, now = c.now || {};
    var today = String(now.date || '');
    var win = c.window || {};
    function toMin(s) {
      var p = String(s == null ? '' : s).split(':');
      if (p.length < 2) return -1;
      var h = parseInt(p[0], 10), m = parseInt(p[1], 10);
      if (isNaN(h) || isNaN(m)) return -1;
      return h * 60 + m;
    }
    function pad2(n) { return (n < 10 ? '0' : '') + n; }
    function toHm(n) { return pad2(Math.floor(n / 60)) + ':' + pad2(Math.round(n % 60)); }
    var from = toMin(win.from || '19:30'), to = toMin(win.to || '22:30');
    var nowMin = toMin(now.hm);
    var isToday = c.isToday !== false && (!c.date || c.date === today);
    if (isToday && nowMin >= 0 && nowMin > from) from = nowMin;   // 不把第一块排到过去
    if (from < 0 || to < 0 || to - from < 45) {
      var leftMin = (to >= 0 && from >= 0) ? Math.max(0, to - from) : 0;
      return { ok: false, needAdjust: true,
               reason: isToday && nowMin > toMin(win.from || '19:30')
                 ? '现在到 ' + toHm(to) + ' 只剩 ' + leftMin + ' 分钟，排不进一个 45 分钟；把结束时间往后调一点就行。'
                 : '这段时间太短，排不进一个 45 分钟',
               blocks: [], conflicts: [], window: { from: from >= 0 ? toHm(from) : '', to: to >= 0 ? toHm(to) : '' } };
    }
    var BLOCK = 45, GAP = 10, MAX = 4;
    /* 今天还剩的课：整段占住，块要绕开 */
    var busy = [];
    (c.courses || []).forEach(function (x) {
      if (!x || Number(x.day) !== Number(now.dow) || !x.start) return;
      var a = toMin(x.start);
      if (a < 0) return;
      var b = x.end ? toMin(x.end) : a + 95;
      if (b <= a) b = a + 95;
      if (b > from) busy.push({ a: a, b: b, name: x.name || '' });
    });
    /* 候选：到期的错题插最前面，其次过期待办，其次今天带提醒的，其次今天没提醒的 */
    var cands = [];
    var mk = (c.mistakes || []).filter(function (m) { return m && m.id; });
    if (mk.length) {
      var subs = [];
      mk.forEach(function (m) {
        var s = String(m.subject || '').trim();
        if (s && subs.indexOf(s) < 0) subs.push(s);
      });
      cands.push({ id: '', text: trimText('过错题 ' + mk.length + ' 道' + (subs.length ? '：' + subs.join('、') : ''), 24),
                   w: -1, date: today, mkIds: mk.map(function (m) { return m.id; }).slice(0, 8) });
    }
    (c.todos || []).forEach(function (t) {
      if (!t || t.done) return;
      var d = String(t.date || '');
      var overdue = d && d < today;
      var isToday = !d || d === today;
      if (!overdue && !isToday) return;
      cands.push({ id: t.id || '', text: trimText(t.text, 24),
                   w: overdue ? 0 : (t.at ? 1 : 2), date: d });
    });
    /* v200 F1：目标未完成步骤排在过期待办之后、今日待办之前，块带 goalId/stepIndex。 */
    (c.goals || []).forEach(function (g) {
      if (!g || g.status === 'done') return;
      (g.steps || []).forEach(function (s, si) {
        if (!s || s.done) return;
        cands.push({ id: '', text: trimText('「' + (g.title || '') + '」·' + (s.text || ''), 24),
                     w: 1, date: today, goalId: g.id || '', stepIndex: si });
      });
    });
    cands.sort(function (x, y) { return x.w - y.w || (x.date < y.date ? -1 : 1); });

    var blocks = [], used = {}, cur = from;
    while (cur + BLOCK <= to && blocks.length < MAX) {
      var hit = null;
      busy.forEach(function (b) {
        if (cur + BLOCK > b.a && cur < b.b) hit = b;
      });
      if (hit) { cur = hit.b + GAP; continue; }
      var pick = null;
      for (var i = 0; i < cands.length; i++) {
        if (!used[cands[i].text]) { pick = cands[i]; break; }
      }
      if (!pick) break;
      used[pick.text] = 1;
      var src = pick.w === -1 ? 'mistake' : (pick.w === 0 ? 'overdue' : (pick.w === 1 ? 'goal' : 'today'));
      blocks.push({ start: toHm(cur), end: toHm(cur + BLOCK), text: pick.text,
                    todo_id: pick.id || '', mistake_ids: pick.mkIds || null,
                    goalId: pick.goalId || '', stepIndex: pick.stepIndex,
                    source: src });
      cur += BLOCK + GAP;
    }
    var conflicts = busy.filter(function (b) { return b.b > from && b.a < to; })
      .map(function (b) { return { name: b.name, start: toHm(b.a), end: toHm(b.b) }; });
    var spare = cands.filter(function (x) { return !used[x.text]; }).map(function (x) { return x.text; });
    return { ok: true, reason: blocks.length ? '' : (cands.length ? '时间被课和课间占满了' : '今天没有要补的事'),
             window: { from: toHm(from), to: toHm(to) },
             blocks: blocks, conflicts: conflicts, left: spare.slice(0, 4) };
  }

  /* v152：本周复盘。数字全部由本地记录算出来（专注、完成、打卡、每天分布），
     模型只在后面的「进展 / 下周建议」里写字，不许改数字。 */
  function weekDigest(ctx) {
    var c = ctx || {}, days = c.days || [];
    var focus = 0, rounds = 0, done = 0, hit = 0, all = 0, best = null;
    days.forEach(function (d) {
      var f = Number(d.focusMin) || 0;
      focus += f;
      rounds += Number(d.focusRounds) || 0;
      done += Number(d.done) || 0;
      hit += Number(d.ckDone) || 0;
      all += Number(d.ckTotal) || 0;
      if (f > 0 && (!best || f > (Number(best.focusMin) || 0))) best = d;
    });
    return {
      ok: true,
      weekStart: String(c.weekStart || ''),
      weekEnd: String(c.weekEnd || ''),
      focusMin: focus, focusRounds: rounds, done: done,
      checkin: { hit: hit, all: all, rate: all ? Math.round(hit / all * 100) : null },
      bestDay: best ? { date: best.date, focusMin: Number(best.focusMin) || 0 } : null,
      days: days, todos: c.todos || [], tasks: c.tasks || [], reviews: c.reviews || [],
      mistakes: { reviewed: Number((c.mistakes || {}).reviewed) || 0,
                  due: Number((c.mistakes || {}).due) || 0 },
      empty: !(focus || done || all)
    };
  }

  /* v199 F2：月 / 学期汇总的纯聚合内核。复用周报同一套 day 字段（focusMin / focusRounds /
     done / ckDone / ckTotal），数字全部本地算，模型只填进展。日均值按有专注的天数摊。 */
  function periodDigest(ctx) {
    var c = ctx || {}, days = c.days || [];
    var focus = 0, rounds = 0, done = 0, hit = 0, all = 0, active = 0, best = null;
    days.forEach(function (d) {
      var f = Number(d.focusMin) || 0;
      focus += f; rounds += Number(d.focusRounds) || 0;
      done += Number(d.done) || 0;
      hit += Number(d.ckDone) || 0; all += Number(d.ckTotal) || 0;
      if (f > 0) active++;
      if (f > 0 && (!best || f > (Number(best.focusMin) || 0))) best = d;
    });
    return {
      ok: true, range: String(c.range || 'period'),
      focusMin: focus, focusRounds: rounds, done: done,
      checkin: { hit: hit, all: all, rate: all ? Math.round(hit / all * 100) : null },
      activeDays: active, dailyAvg: active ? Math.round(focus / active) : 0,
      bestDay: best ? { date: best.date, focusMin: Number(best.focusMin) || 0 } : null,
      mistakes: c.mistakes || {}, days: days,
      empty: !(focus || done || all)
    };
  }
  function monthDigest(ctx) { var r = periodDigest(ctx || {}); r.range = 'month'; return r; }
  function termDigest(ctx) {
    var r = periodDigest(ctx || {});
    r.range = 'term';
    // 最稳的一周：按周分组，取有专注天数最多的那一周（并列取专注分钟更高者）
    var weeks = ctx && ctx.weeks || [];
    if (weeks.length) {
      var steady = weeks.map(function (w) {
        var ds = w.days || [];
        var act = ds.filter(function (d) { return (Number(d.focusMin) || 0) > 0; }).length;
        var fm = ds.reduce(function (s, d) { return s + (Number(d.focusMin) || 0); }, 0);
        return { label: w.label || '', activeDays: act, focusMin: fm };
      }).sort(function (a, b) { return b.activeDays - a.activeDays || b.focusMin - a.focusMin; })[0];
      r.steadiestWeek = steady || null;
    }
    return r;
  }

  /* v199 F2：月 / 学期复盘 Markdown。数字来自 periodDigest，模型只写进展段（extra.advice）。
     表格顶格、前后空行；空数据走空态段。 */
  function periodMarkdown(d, extra) {
    d = d || {}; extra = extra || {};
    var md = [], title = extra.title || (d.range === 'term' ? '学期复盘' : '月度复盘');
    var ds = String(extra.start || ''), de = String(extra.end || '');
    md.push('# ' + title + (ds ? '（' + ds.slice(5) + ' ~ ' + de.slice(5) + '）' : ''), '');
    md.push('## 数字', '');
    if (d.empty) {
      md.push('- 这段时间本地还没记下专注、待办或打卡，先过一阵再来看', '');
    } else {
      md.push('- 专注 ' + d.focusMin + ' 分钟 / ' + d.focusRounds + ' 轮');
      md.push('- 完成待办 ' + d.done + ' 件');
      md.push('- 日均专注 ' + d.dailyAvg + ' 分钟（' + d.activeDays + ' 个有效天数）');
      md.push('- 打卡 ' + (d.checkin ? (d.checkin.hit + '/' + d.checkin.all
        + (d.checkin.rate === null ? '' : '（' + d.checkin.rate + '%）')) : '0/0'));
      if (d.bestDay) md.push('- 最能坐住的一天：' + d.bestDay.date.slice(5) + '（' + d.bestDay.focusMin + ' 分钟）');
      if (d.steadiestWeek) md.push('- 最稳的一段：' + d.steadiestWeek.label + '（' + d.steadiestWeek.activeDays + ' 天有专注）');
      md.push('');
    }
    if ((d.days || []).length) {
      md.push('## 每天', '');
      md.push('| 日期 | 专注 | 完成 | 打卡 |');
      md.push('| --- | --- | --- | --- |');
      (d.days || []).forEach(function (x) {
        md.push('| ' + String(x.date || '') + ' | ' + (Number(x.focusMin) || 0) + ' | '
          + (Number(x.done) || 0) + ' | ' + (Number(x.ckDone) || 0) + '/' + (Number(x.ckTotal) || 0) + ' |');
      });
      md.push('');
    }
    if (extra.advice) { md.push('## 进展与建议', '', String(extra.advice), ''); }
    return md.join('\n');
  }

  var WD_CN = ['', '一', '二', '三', '四', '五', '六', '日'];
  function weekMarkdown(d, extra) {
    d = d || {}; extra = extra || {};
    var md = [], ds = String(d.weekStart || ''), de = String(d.weekEnd || '');
    md.push('# 本周复盘（' + (ds ? ds.slice(5) : '') + ' ~ ' + (de ? de.slice(5) : '') + '）', '');
    md.push('## 数字', '');
    if (d.empty) {
      md.push('- 这周本地还没记下专注、待办或打卡，先过一周再来看', '');
    } else {
      md.push('- 专注 ' + d.focusMin + ' 分钟 / ' + d.focusRounds + ' 轮');
      md.push('- 完成待办 ' + d.done + ' 件');
      md.push('- 打卡 ' + (d.checkin ? (d.checkin.hit + '/' + d.checkin.all
        + (d.checkin.rate === null ? '' : '（' + d.checkin.rate + '%）')) : '0/0'));
      if (d.bestDay) md.push('- 最能坐住的一天：' + d.bestDay.date.slice(5) + '（' + d.bestDay.focusMin + ' 分钟）');
      md.push('');
    }
    if (ds) md.push('> 数字来自本地记录：' + ds + ' 至 ' + de + '，模型只写下面的进展和建议。', '');
    if ((d.days || []).length) {
      md.push('## 每天', '');
      md.push('| 日期 | 专注 | 完成 | 打卡 |');
      md.push('| --- | --- | --- | --- |');
      (d.days || []).forEach(function (x) {
        var dow = WD_CN[Number(x.dow) || 0] || '';
        md.push('| ' + String(x.date || '').slice(5) + ' 周' + dow + ' | '
          + (Number(x.focusMin) || 0) + ' 分钟 | ' + (Number(x.done) || 0) + ' 件 | '
          + (Number(x.ckDone) || 0) + '/' + (Number(x.ckTotal) || 0) + ' |');
      });
      md.push('');
    }
    if ((d.todos || []).length) {
      md.push('## 做完的事', '');
      (d.todos || []).slice(0, 20).forEach(function (t) {
        md.push('- ' + String(t.text || '') + (t.date ? '（' + String(t.date).slice(5) + '）' : ''));
      });
      md.push('');
    }
    if ((d.tasks || []).length) {
      md.push('## 打卡', '');
      (d.tasks || []).forEach(function (t) {
        md.push('- ' + String(t.name || '') + ' ' + (Number(t.hit) || 0) + '/' + (Number(t.all) || 0));
      });
      md.push('');
    }
    if (d.mistakes && (d.mistakes.reviewed || d.mistakes.due)) {
      md.push('## 错题', '');
      if (d.mistakes.reviewed) md.push('- 这周过了 ' + d.mistakes.reviewed + ' 道错题');
      if (d.mistakes.due) md.push('- 还有 ' + d.mistakes.due + ' 道到期没看');
      md.push('');
    }
    if (extra.progress) { md.push('## 这周的进展', '', String(extra.progress), ''); }
    if ((d.reviews || []).length) {
      md.push('## 回顾', '');
      (d.reviews || []).slice(-6).forEach(function (r) { md.push('- ' + String(r.text || '')); });
      md.push('');
    }
    if (extra.advice) { md.push('## 下周建议', '', String(extra.advice), ''); }
    return md.join('\n');
  }

  /* v153：错题本——间隔按 1/3/7/15/30 天往上滚，翻满五遍算记住 */
  var MISTAKE_GAP = [1, 3, 7, 15, 30];
  function p2(n) { return (n < 10 ? '0' : '') + n; }
  function dayAdd(day, n) {
    var p = String(day || '').split('-');
    var d = new Date(Number(p[0]), Number(p[1]) - 1, Number(p[2]));
    d.setDate(d.getDate() + (Number(n) || 0));
    return d.getFullYear() + '-' + p2(d.getMonth() + 1) + '-' + p2(d.getDate());
  }
  function mistakeStage(m) {
    return Math.max(0, Math.min(MISTAKE_GAP.length, Number(m && m.stage) || 0));
  }
  function mistakeNext(stage, from) {
    var s = Math.max(0, Math.min(MISTAKE_GAP.length - 1, Number(stage) || 0));
    return dayAdd(from, MISTAKE_GAP[s]);
  }
  /* 过一遍：stage 往前走一格；满五格就归档，不再排期 */
  function mistakeReview(m, day) {
    var s = mistakeStage(m) + 1;
    if (s >= MISTAKE_GAP.length) return { stage: s, next: '', done: true, gap: 0 };
    return { stage: s, next: mistakeNext(s, day), done: false, gap: MISTAKE_GAP[s] };
  }
  function mistakeDue(list, day) {
    var t = String(day || '');
    return (list || []).filter(function (m) {
      return m && !m.archived && String(m.next || '') && String(m.next) <= t;
    });
  }
  function mistakeStats(list, day) {
    var arr = (list || []).filter(Boolean);
    var learned = arr.filter(function (m) {
      return m.archived || mistakeStage(m) >= MISTAKE_GAP.length;
    }).length;
    return { total: arr.length, due: mistakeDue(arr, day).length,
             learned: learned, learning: arr.length - learned };
  }

  /* v198：消息到达提醒的纯函数（不碰 DOM / DB / 模型） */
  function notifySrcTag(k) { return k === 'qq' ? 'QQ' : (k === 'wx' ? '微信' : String(k || '插件')); }
  function notifyUnread(inbox) {
    var acc = {};
    (inbox || []).forEach(function (m) {
      if (!m || m.acked) return;
      var k = String(m.src || '?');
      acc[k] = (acc[k] || 0) + (Number(m.unread) || 1);
    });
    return acc;
  }
  function notifyMerge(last, src, now, windowMs) {
    var lastAt = Number(last && last[src] || 0);
    var merged = (now - lastAt) < Number(windowMs || 60000);
    var n = merged ? (Number(last && last[src + ':n'] || 1) + 1) : 1;
    return { merged: merged, n: n };
  }
  function notifyBubble(tag, name, text, n) {
    var body = name ? name + '：' + text : text;
    return n > 1 ? tag + ' ' + n + ' 条新消息（最新：' + body + '）' : tag + ' · ' + body;
  }
  function notifyMissedSummary(acc) {
    var parts = Object.keys(acc || {}).map(function (k) { return notifySrcTag(k) + ' ' + acc[k] + ' 条'; });
    return parts.length ? '你不在的时候 ' + parts.join('、') : '';
  }

  /* v221 P2：记忆召回评分的唯一纯实现。DOM、存储和使用计数回写都留在外层。 */
  function memoryTokens(s) {
    var clean = String(s == null ? '' : s).toLowerCase()
      .replace(/[^\u4e00-\u9fa5a-z0-9]+/g, ' ').trim();
    var out = new Set();
    clean.split(/\s+/).forEach(function (p) {
      if (!p) return;
      if (/^[a-z0-9]+$/.test(p)) { out.add(p); return; }
      if (p.length === 1) { out.add(p); return; }
      for (var i = 0; i < p.length - 1; i++) out.add(p.slice(i, i + 2));
    });
    return out;
  }

  function memoryActive(items, now) {
    var t = Number(now) || Date.now();
    return (Array.isArray(items) ? items : []).filter(function (it) {
      if (!it || it.deleted) return false;
      if (it.expiresAt) {
        var exp = Date.parse(it.expiresAt);
        if (!Number.isNaN(exp) && exp < t) return false;
      }
      return true;
    });
  }

  function memoryScore(it, q, qs, now) {
    var hay = String(it.text || '') + ' ' + (it.tags || []).join(' ') + ' ' + (it.aliases || []).join(' ');
    var ts = memoryTokens(hay);
    var hit = 0;
    qs.forEach(function (tok) { if (ts.has(tok)) hit++; });
    var tagHit = (it.tags || []).filter(function (tag) { return tag && q.indexOf(tag) >= 0; }).length;
    var aliasHit = (it.aliases || []).filter(function (a) {
      return a && (q.indexOf(a) >= 0 || a.indexOf(q) >= 0);
    }).length;
    var age = Math.max(0, (now - Date.parse(it.createdAt || 0)) / 864e5);
    var recency = Math.pow(0.5, age / (it.kind === 'legacy' ? 90 : 30));
    var lexical = Math.min(6, hit) + aliasHit * 2 + tagHit * 1.2;
    var base = (Number(it.weight) || 3) * 0.35 + recency * 1.0
      + Math.log10(1 + (Number(it.uses) || 0)) * 0.3
      + (Number(it.confidence) == null ? 0.6 : Number(it.confidence)) * 0.5;
    return { score: lexical + base, lexical: lexical, base: base, hit: hit, tagHit: tagHit, aliasHit: aliasHit };
  }

  function rankMemories(items, query, opts) {
    var o = opts || {};
    var now = Number(o.now) || Date.now();
    var limit = Number(o.limit) || 6;
    var threshold = o.threshold == null ? 2.2 : Number(o.threshold);
    var minConfidence = o.minConfidence == null ? 0.5 : Number(o.minConfidence);
    var q = String(query == null ? '' : query).trim();
    var qs = memoryTokens(q);
    var fallback = qs.size === 0 && o.fallback !== false;
    var ranked = [];
    memoryActive(items, now).forEach(function (it) {
      var confidence = Number(it.confidence == null ? 0.6 : it.confidence);
      if (!o.includeLowConfidence && confidence < minConfidence) return;
      var parts = memoryScore(it, q, qs, now);
      if (!fallback) {
        if (!parts.hit && !parts.tagHit && !parts.aliasHit) return;
        if (parts.score < threshold) return;
      } else {
        // 后台无主题任务不注入全量记忆，只兜底高权重、较新的长期事实。
        if ((Number(it.weight) || 3) < 4 || parts.base < 2.6) return;
      }
      ranked.push({ item: it, score: parts.score });
    });
    ranked.sort(function (a, b) { return b.score - a.score; });
    return ranked.slice(0, limit);
  }

  function formatMemoryBlock(ranked) {
    return (Array.isArray(ranked) ? ranked : []).map(function (x) {
      var it = x && x.item ? x.item : x;
      var ds = String(it.createdAt || '').slice(0, 10);
      return (ds ? ds + '：' : '') + it.text;
    }).join('；');
  }

  function buildMemoryBlock(items, query, opts) {
    var ranked = rankMemories(items, query, opts);
    var text = formatMemoryBlock(ranked);
    return text ? '[相关回忆] ' + text : '';
  }

  /* v275：主动闲聊统一节奏状态机——从“限制少说”改为“更自由、更像陪伴”。
     只决定“现在走哪个出口”，不生成文案、不碰 DOM/DB。事务、用户直接应答和
     危机干预在任何退避状态之前豁免；普通提醒走 notify/silent，不制造回复压力。 */
  var RHYTHM = {
    // 聊完 5 分钟后就可以自然再开口，不再一压半小时
    PROTECT_MS: 5 * 60 * 1000,
    BASE_MS: { active: 15 * 60 * 1000, normal: 30 * 60 * 1000, quiet: Infinity },
    // 没回复只会慢慢放慢节奏，不再永久暂停到用户先开口
    MAX_UNANSWERED: 6,
    MAX_BACKOFF_MS: 90 * 60 * 1000,
    CIRCUIT_PER_DAY_KIND: 60,
    // 白天到睡前连续陪伴，不再把午间/傍晚切开
    ACTIVE_WINDOWS: [[8 * 60, 23 * 60]]
  };

  function rhythmState(s) {
    s = s && typeof s === 'object' ? s : {};
    return {
      unanswered: Math.max(0, Number(s.unanswered) || 0),
      nextAllowedAt: Number(s.nextAllowedAt) || 0,
      pausedUntilUserReply: !!s.pausedUntilUserReply,
      mutedUntil: Number(s.mutedUntil) || 0,
      lastProactiveAt: Number(s.lastProactiveAt) || 0,
      lastUserReplyAt: Number(s.lastUserReplyAt) || 0,
      lastTopicKey: String(s.lastTopicKey || ''),
      dayKey: String(s.dayKey || ''),
      circuit: s.circuit && typeof s.circuit === 'object' ? s.circuit : {}
    };
  }

  function rhythmDayKey(now) {
    var d = new Date(Number(now) || Date.now());
    return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
  }

  function rhythmMinutes(d) {
    return d.getHours() * 60 + d.getMinutes();
  }

  function rhythmInActiveWindow(now) {
    var d = new Date(Number(now) || Date.now());
    var m = rhythmMinutes(d);
    return RHYTHM.ACTIVE_WINDOWS.some(function (w) { return m >= w[0] && m < w[1]; });
  }

  function rhythmNextActiveStart(now) {
    var t = new Date(Number(now) || Date.now());
    var m = rhythmMinutes(t);
    for (var i = 0; i < RHYTHM.ACTIVE_WINDOWS.length; i++) {
      var w = RHYTHM.ACTIVE_WINDOWS[i];
      if (m < w[0]) {
        t.setHours(Math.floor(w[0] / 60), w[0] % 60, 0, 0);
        return t.getTime();
      }
    }
    // 22:30 后和 23:00–次日 8:00 都不补发，直接落到下一个 8:00。
    t.setDate(t.getDate() + 1);
    t.setHours(8, 0, 0, 0);
    return t.getTime();
  }

  function rhythmDeferToWindow(ts) {
    var t = Number(ts) || Date.now();
    return rhythmInActiveWindow(t) ? t : rhythmNextActiveStart(t);
  }

  function rhythmUserMessage(state, now) {
    var s = rhythmState(state);
    var at = Number(now) || Date.now();
    s.unanswered = 0;
    s.nextAllowedAt = 0;
    s.pausedUntilUserReply = false;
    s.lastUserReplyAt = at;
    return s;
  }

  function rhythmAfterSent(state, event, ctx) {
    var s = rhythmState(state);
    var e = event || {};
    var c = ctx || {};
    var now = Number(c.now || e.at || Date.now());
    var counts = e.countsResponse !== false &&
      (e.kind === 'proactive' || e.kind === 'suggest' || e.kind === 'care' ||
       e.kind === 'nonurgent_qq' || e.expectReply === true);
    s.lastProactiveAt = now;
    if (e.topicKey) s.lastTopicKey = String(e.topicKey);
    if (counts) {
      s.unanswered += 1;
      s.pausedUntilUserReply = false;
      var freq = c.frequency === 'active' ? 'active' : 'normal';
      var base = RHYTHM.BASE_MS[freq];
      // 线性温和退避（最多放慢到 90 分钟），而不是指数级越等越久
      var steps = Math.min(Math.max(0, s.unanswered - 1), 4);
      var delay = Math.min(RHYTHM.MAX_BACKOFF_MS, base * (1 + steps * 0.5));
      s.nextAllowedAt = rhythmDeferToWindow(now + delay);
    }
    var dayKey = rhythmDayKey(now);
    if (s.dayKey !== dayKey) { s.dayKey = dayKey; s.circuit = {}; }
    var bucket = String(e.circuitKey || e.kind || 'proactive');
    s.circuit[bucket] = (Number(s.circuit[bucket]) || 0) + 1;
    return s;
  }

  function rhythmDecision(event, state, context) {
    var e = event || {};
    var c = context || {};
    var now = Number(c.now || e.at || Date.now());
    var s = rhythmState(state);
    var freq = c.frequency === 'active' || c.frequency === 'quiet' ? c.frequency : 'normal';

    function deny(reason, channel) {
      return { allow: false, channel: channel || 'silent', reason: reason, state: s };
    }
    function allow(channel, reason) {
      return { allow: true, channel: channel || 'bubble', reason: reason || 'allow', state: s };
    }

    // 安全与事务通道永远优先，且不写陪伴未回计数。
    if (e.kind === 'crisis' || e.priority === 'P0_CRISIS') {
      return allow('bubble', 'crisis-exempt');
    }
    if (e.kind === 'transaction' || e.priority === 'P0' || e.priority === 'P1') {
      return allow(e.silent ? 'silent' : 'notify', 'transaction-exempt');
    }
    if (e.kind === 'direct' || e.kind === 'result' || e.expectUser === true) {
      return allow('bubble', 'direct-response');
    }

    if (freq === 'quiet') return deny('quiet-mode');
    if (c.muted === true || s.mutedUntil > now) return deny('muted');
    if (c.focusing === true) return deny('focusing');
    if (c.presence === 'away' || c.presence === 'sleep') return deny('presence-' + c.presence);
    if (c.fullscreen === true || c.game === true || c.video === true) return deny('fullscreen-or-immersive');
    if (c.dnd === true) return deny('dnd');
    if (!rhythmInActiveWindow(now)) return deny('outside-active-hours');
    // 兼容旧数据里的 pausedUntilUserReply，但不再用它把陪伴永久关掉
    if (s.lastUserReplyAt && now - s.lastUserReplyAt < RHYTHM.PROTECT_MS) {
      return deny('dialog-protection');
    }
    if (s.nextAllowedAt > now) return deny('backoff', 'silent');
    if (c.topicDuplicate === true || (e.topicKey && c.activeTopicKey === e.topicKey && c.topicLocked === true)) {
      return deny('duplicate-topic');
    }
    var dayKey = rhythmDayKey(now);
    var dayCount = s.dayKey === dayKey ? (Number(s.circuit[e.circuitKey || e.kind]) || 0) : 0;
    if (dayCount >= RHYTHM.CIRCUIT_PER_DAY_KIND) return deny('dev-circuit-breaker', 'error');
    return allow('bubble', 'ready');
  }

  /* v275：主动陪聊挑话题——更偏陪伴：快到点的待办/快上课/临期倒数日先提醒，
     其余时候只要安静了一会儿就优先随口陪聊，其次才是普通学习提醒。
     同一 topic 当天说过就不再重复；学习提醒在提示里会拆成两条消息，闲聊只说一两句。 */
  function proactivePick(facts, opts) {
    facts = facts || {};
    opts = opts || {};
    var said = Array.isArray(opts.said) ? opts.said : [];
    function has(k) { return said.indexOf(k) >= 0; }
    function tOf(x) { return String((x && x.text) || '').slice(0, 26); }
    function joinNames(xs, n) {
      return (xs || []).slice(0, n || 3).map(function (x) {
        return typeof x === 'string' ? x : tOf(x);
      }).filter(Boolean).join('、');
    }
    var tk = String(facts.today || '');
    var h = Number(facts.h);
    if (!isFinite(h)) h = new Date().getHours();
    var slot = Number(facts.slot);
    if (!isFinite(slot)) slot = Math.floor((h * 60 + (Number(facts.mm) || 0)) / 180);
    var cands = [];
    function add(prio, topic, fact, hint) {
      if (!topic || has(topic)) return;
      cands.push({ kind: 'study', prio: prio, topic: topic, fact: fact || '', hint: hint || '' });
    }
    if (facts.soonTodo && (facts.soonTodo.text || facts.soonTodo.id)) {
      var st = facts.soonTodo;
      add(1, 'todo:' + (st.id || tOf(st)) + ':' + tk + ':' + (st.hm || ''),
        '待办「' + tOf(st) + '」' + (st.hm ? '（' + st.hm + ' 到点）' : ''), '这条待办快到点了，可以顺带推一下');
    }
    if (facts.upcomingClass && facts.upcomingClass.name) {
      var uc = facts.upcomingClass;
      add(2, 'class:' + uc.name + ':' + (uc.start || '') + ':' + tk,
        '今天 ' + (uc.start || '稍后') + ' 的课「' + String(uc.name).slice(0, 20) + '」'
          + (uc.place ? '（' + String(uc.place).slice(0, 16) + '）' : ''),
        (uc.left != null && isFinite(Number(uc.left))) ? ('还有约 ' + Number(uc.left) + ' 分钟上课') : '快上课了');
    }
    var od = (facts.overdue || [])[0];
    if (h >= 9 && od && (od.text || od.id)) {
      add(3, 'overdue:' + (od.id || tOf(od)) + ':' + tk,
        '过期还没勾掉的待办「' + tOf(od) + '」', '已经拖过日期了，别催太凶，轻轻提一句');
    }
    var ds = facts.dueSoon;
    if (ds && ds.name) {
      var diff = Number(ds.diff);
      if (isFinite(diff) && diff >= 0 && diff <= 3) {
        add(4, 'due:' + String(ds.name).slice(0, 20) + ':' + tk,
          '倒数日「' + String(ds.name).slice(0, 20) + '」' + (diff === 0 ? '就是今天' : ('还有 ' + diff + ' 天')),
          '日子近了，可以提一句准备');
      }
    }
    var opens = facts.openTodos || [];
    if (h >= 9 && opens.length) {
      add(6, 'todos:' + tk + ':' + opens.length,
        '还有 ' + opens.length + ' 条待办没勾' + (joinNames(opens, 2) ? '：' + joinNames(opens, 2) : ''),
        '挑一条提一下就行，别把清单全念出来');
    }
    var pend = facts.pendingCk || [];
    if (h >= 12 && (pend.length || Number(facts.ckTotal) > 0)) {
      var done = Number(facts.ckDone) || 0, tot = Number(facts.ckTotal) || (done + pend.length);
      if (pend.length) {
        add(7, 'ck:' + tk + ':' + done + '/' + tot,
          '打卡还差 ' + pend.length + ' 个' + (joinNames(pend, 2) ? '：' + joinNames(pend, 2) : '')
            + '（已完成 ' + done + '/' + tot + '）', '今天打卡还没收尾');
      }
    }
    var mk = Number(facts.mistakes) || 0;
    if (h >= 10 && mk > 0) {
      add(8, 'mk:' + tk + ':' + mk, '错题本今天有 ' + mk + ' 道到期该复习', '错题复习提醒');
    }
    var g = facts.goal;
    if (h >= 10 && g && g.title && g.step) {
      add(9, 'goal:' + (g.id || g.title) + ':' + String(g.step).slice(0, 24),
        '目标「' + String(g.title).slice(0, 20) + '」下一步还没做：' + String(g.step).slice(0, 30),
        '只要推一下下一步的小动作');
    }
    // 陪伴优先：只要安静够久，就把随口搭话放进候选，排在临期安排之后、常规学习提醒之前。
    var idleNeed = Number(opts.idleCasualMin);
    if (!isFinite(idleNeed) || idleNeed <= 0) idleNeed = 20;
    if (Number(facts.idleMin) >= idleNeed) {
      var ck2 = 'casual:' + tk + ':' + slot;
      if (!has(ck2)) cands.push({ kind: 'casual', prio: 5, topic: ck2, fact: '', hint: '' });
    }
    if (cands.length) {
      cands.sort(function (a, b) { return a.prio - b.prio; });
      return cands[0];
    }
    return null;
  }

  /* v242：早安/晚安触发判定。pure 层只算「该不该发」，不碰 DB。
     opts: { morning, night, morningFrom, morningTo, nightFrom, nightTo, present, quiet, dayKey } */
  function greetHm(s, fallback) {
    var m = /^(\d{1,2}):(\d{2})$/.exec(String(s == null ? '' : s).trim());
    if (!m) return fallback;
    var h = Number(m[1]), mi = Number(m[2]);
    if (!isFinite(h) || !isFinite(mi) || h < 0 || h > 23 || mi < 0 || mi > 59) return fallback;
    return h * 60 + mi;
  }
  function greetDayKey(now) {
    var d = now instanceof Date ? now : new Date(now);
    return d.getFullYear() + '-' + pad2(d.getMonth() + 1) + '-' + pad2(d.getDate());
  }
  function greetDue(now, state, opts) {
    var o = opts || {};
    if (o.quiet || !o.present) return '';
    var d = now instanceof Date ? now : new Date(now);
    var minutes = d.getHours() * 60 + d.getMinutes();
    var day = o.dayKey || greetDayKey(d);
    var st = state && typeof state === 'object' ? state : {};
    // v243：兼容旧字段 lastM/lastN（之前前端写错字段名导致每分钟重复发早安/晚安）
    if (o.morning !== false && st.m !== day && st.lastM !== day) {
      var mf = greetHm(o.morningFrom, 7 * 60), mt = greetHm(o.morningTo, 11 * 60);
      if (minutes >= mf && minutes < mt) return 'morning';
    }
    if (o.night !== false && st.n !== day && st.lastN !== day) {
      var nf = greetHm(o.nightFrom, 22 * 60 + 30), nt = greetHm(o.nightTo, 23 * 60 + 30);
      var inNight = nt > nf ? (minutes >= nf && minutes < nt) : (minutes >= nf || minutes < nt);
      if (inNight) return 'night';
    }
    return '';
  }

  /* v242：把用户回答「今天学了什么」整理成 day_log 参数；识别常见时长说法与课程名。
     返回 null 表示这条更像指令/无关话，不自动记。 */
  function studyCnNumber(s) {
    var map = { '半': 0.5, '一': 1, '二': 2, '两': 2, '三': 3, '四': 4, '五': 5, '六': 6, '七': 7, '八': 8, '九': 9, '十': 10 };
    if (!s) return 0;
    if (s.length === 1) return map[s] || 0;
    if (s === '十') return 10;
    if (s[0] === '十') return 10 + (map[s[1]] || 0);
    if (s[s.length - 1] === '十') return (map[s[0]] || 0) * 10;
    if (s.length >= 2 && s[1] === '十') return (map[s[0]] || 0) * 10 + (map[s[2]] || 0);
    return 0;
  }
  function studyAnswerToLog(text, opts) {
    var raw = String(text == null ? '' : text).replace(/\s+/g, ' ').trim();
    if (raw.length < 2) return null;
    if (/^(帮我|请|麻烦|把|打开|查一下|查查|提醒|记一下待办|定个|取消)/.test(raw)
        && !/(学了|复习了|看了|做了|写了|背了|刷了|练了|读了|上课|作业|论文|实验)/.test(raw)) return null;
    if (raw.length > 160) raw = raw.slice(0, 160);
    var note = raw.length > 60 ? raw.slice(0, 60) : raw;
    var mins = 0;
    var hr = raw.match(/(\d+(?:\.\d+)?)\s*(?:个)?\s*(?:小时|钟头|h\b|hr)/i);
    if (hr) mins += Math.round(parseFloat(hr[1]) * 60);
    var cnHr = raw.match(/([一二两三四五六七八九十]+)?\s*(?:个)?\s*(半)?\s*(?:小时|钟头)/);
    if (!hr && cnHr && (cnHr[1] || cnHr[2])) {
      mins += Math.round(((cnHr[1] ? studyCnNumber(cnHr[1]) : 0) + (cnHr[2] ? 0.5 : 0)) * 60);
    }
    var mi = raw.match(/(\d+)\s*(?:分钟|min\b)/i);
    if (mi) mins += parseInt(mi[1], 10);
    var cnMi = raw.match(/([一二两三四五六七八九十]+)\s*分钟/);
    if (!mi && cnMi) mins += Math.round(studyCnNumber(cnMi[1]) * 60);

    var body = raw.replace(/\d+(?:\.\d+)?\s*(?:个)?\s*(?:小时|钟头|分钟|h\b|hr\b|min\b)/gi, ' ')
      .replace(/(?:[一二两三四五六七八九十]+\s*)?(?:个)?\s*(?:半)?\s*(?:小时|钟头)/g, ' ')
      .replace(/[一二两三四五六七八九十]+\s*分钟/g, ' ')
      .replace(/\s+/g, ' ').trim();
    if (/(今天|今晚|白天|下午|晚上)?\s*(没怎么学|没有学|没学习|没学|没看|没写|摸鱼|摆烂)/.test(raw)
        && !/(写完|做完|复习完|背完|刷完|练完)/.test(raw)) {
      return { note: note, topics: [] };
    }
    var topics = [];
    var courses = Array.isArray(opts && opts.courses) ? opts.courses : [];
    courses.forEach(function (c) {
      var name = String((c && c.name) || '').trim();
      if (name.length >= 2 && raw.indexOf(name) >= 0 && topics.indexOf(name) < 0 && topics.length < 6) {
        topics.push(name.slice(0, 12));
      }
    });
    var lead = /^(今天|今晚|昨天|白天|上午|下午|晚上|我|刚才|刚刚|自习|学习|复习|预习|做了|写了|看了|学了|背了|刷了|练了|读了|上了|一点|一些|会儿|了|还|又|学|看|做|写|背|刷|练|读)+/;
    var tail = /(了|一点|一些|一会儿|会儿|一阵|很久|挺久|来着|左右|吧|呀|啊|呢|。|，|,)+$/;
    var stops = { '大概': 1, '大约': 1, '差不多': 1, '左右': 1, '可能': 1, '应该': 1, '然后': 1, '今天': 1, '晚上': 1 };
    if (!topics.length) {
      body.split(/[，,。；;、\n]|然后|还有|以及|顺便|和|跟|加/).forEach(function (part) {
        part = String(part || '').replace(lead, '').replace(tail, '').trim();
        if (part.length < 2 || part.length > 14 || stops[part]) return;
        if (/^(没|没有|不|忘|不知道|玩|休息|摸鱼|摆烂|打游戏|刷视频)/.test(part)) return;
        if (topics.indexOf(part) < 0 && topics.length < 6) topics.push(part);
      });
    }
    if (!topics.length && !mins) {
      if (!/(学|复习|看|做|写|背|刷|练|读|课|作业|论文|实验|英语|数学|编程|考试|没|忘|玩|休息|摆烂|摸鱼)/.test(raw)) return null;
    }
    var out = { note: note, topics: topics };
    if (mins > 0) out.study_min = mins;
    return out;
  }

  /* v246：每天自动展示一次 QQ 空间好友动态的定时任务提示（调度种子用，<=300 字）。 */
  var FRIEND_DIGEST_PROMPT = '每天这一次，主动看看 QQ 空间好友们最近发了什么：先调用 qq_qzone_friends（count=8）查好友最近动态，再用自己的语气挑 1～6 条跟主人说清谁发了什么、配图或转发大意，像平时聊天分享，别只念工具结果。如果没看到可见动态或工具失败就如实说，不要编。这次回复会直接显示给主人：不要调用 notify_user，也不要只说“我去看看”。';
  function friendDigestTaskPrompt() { return FRIEND_DIGEST_PROMPT; }

  /* v250：每天固定时段主动督促复习的定时任务提示（调度种子用，<=300 字）。 */
  var REVIEW_REMIND_PROMPT = '每天这一次，主动督促主人复习：先调用 review_list 看复习计划里今天该过几条、逾期几条、都是哪些科目章节。如果有今天到期或逾期的，用两三句像平时聊天那样提醒主人今天要过哪几样、哪些已经拖了，问一句要不要现在就开始；别列长清单、别念工具结果。如果今天没有到期也没有逾期，就别硬找话说，只回一句很短的“今天没有要复习的”之类即可。这次回复会直接显示给主人：不要调用 notify_user，也不要说“我去看看”。';
  function reviewRemindTaskPrompt() { return REVIEW_REMIND_PROMPT; }

  return {
    RHYTHM: RHYTHM,
    greetDue: greetDue,
    friendDigestTaskPrompt: friendDigestTaskPrompt,
    reviewRemindTaskPrompt: reviewRemindTaskPrompt,
    studyAnswerToLog: studyAnswerToLog,
    proactivePick: proactivePick,
    rhythmState: rhythmState,
    rhythmDayKey: rhythmDayKey,
    rhythmInActiveWindow: rhythmInActiveWindow,
    rhythmNextActiveStart: rhythmNextActiveStart,
    rhythmDeferToWindow: rhythmDeferToWindow,
    rhythmUserMessage: rhythmUserMessage,
    rhythmAfterSent: rhythmAfterSent,
    rhythmDecision: rhythmDecision,
    memoryTokens: memoryTokens, memoryActive: memoryActive,
    memoryScore: memoryScore, rankMemories: rankMemories,
    formatMemoryBlock: formatMemoryBlock, buildMemoryBlock: buildMemoryBlock,
    TOOL_INTENT: TOOL_INTENT, wantsTools: wantsTools, intentOf: intentOf,
    pluginActionIntent: pluginActionIntent, studyLogIntent: studyLogIntent,
    unsupportedActionClaim: unsupportedActionClaim,
    textualToolName: textualToolName, stripTextualToolCalls: stripTextualToolCalls,
    contextActionIntent: contextActionIntent,
    contextAuthorityBlock: contextAuthorityBlock,
    friendlyNetworkError: friendlyNetworkError,
    groupDoneTodos: groupDoneTodos, todoDoneDay: todoDoneDay,
    petPixelMask: petPixelMask,
    hitRectVisible: hitRectVisible,
    memoryIntentOf: memoryIntentOf,
    FG_SELF: FG_SELF, FG_RULES: FG_RULES, fgKindOf: fgKindOf, isFun: isFun,
    bigrams: bigrams, scoreLines: scoreLines, recallLines: recallLines,
    vtuple: vtuple, cmpVer: cmpVer, isNewer: isNewer,
    trimText: trimText, fmtSize: fmtSize, offlineBrief: offlineBrief,
    planEvening: planEvening, weekDigest: weekDigest, weekMarkdown: weekMarkdown,
    periodDigest: periodDigest, monthDigest: monthDigest, termDigest: termDigest,
    periodMarkdown: periodMarkdown,
    MISTAKE_GAP: MISTAKE_GAP, dayAdd: dayAdd, mistakeNext: mistakeNext,
    mistakeReview: mistakeReview, mistakeDue: mistakeDue, mistakeStats: mistakeStats,
    notifySrcTag: notifySrcTag, notifyUnread: notifyUnread, notifyMerge: notifyMerge,
    notifyBubble: notifyBubble, notifyMissedSummary: notifyMissedSummary,
    toolIntentTag: toolIntentTag, escalateOnReply: escalateOnReply, looksLikeToolPromise: looksLikeToolPromise, readQueryTag: readQueryTag,
    patCooldown: patCooldown,
    courseReminder: courseReminder, jwglCard: jwglCard, jwglHeartbeat: jwglHeartbeat,
    qqFingerprint: qqFingerprint, qqWatermark: qqWatermark, qqTriage: qqTriage,
    termMatch: termMatch, parseTerm: parseTerm, expectedTerm: expectedTerm
  };
});

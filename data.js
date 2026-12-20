/* v237：静态数据表从 app.js 抽出，app.js 启动时通过 window.WP_DATA 解构引用。
   数据本身未做改动，只集中放置，减少 app.js 体积。 */
window.WP_DATA = Object.freeze({
  DOMAIN_PATHS: {
    memory: () => (DB.mem && DB.mem.items) || [],
    memory_core: () => (DB.mem && DB.mem.core !== undefined) ? DB.mem.core : null,
    memory_file: () => DB.memFile !== undefined ? DB.memFile : null,
    goals: () => DB.goals || [],
    todos: () => DB.todos || [],
    dues: () => DB.dues || [],
    focus: () => DB.focus || [],
    schedules: () => DB.sched || [],
    courses: () => DB.courses || [],
    checkins: () => DB.checkins || {},
    checkin_tasks: () => DB.ckTasks || [],
    mistakes: () => DB.mistakes || [],
    inbox: () => DB.inbox || [],
    done_days: () => DB.doneDays || {}
  },
  PRESETS: [
    { n: '元旦', d: '2027-01-01' },
    { n: '圣诞', d: '2026-12-25' },
    { n: '五一', d: '2027-05-01' },
    { n: '国庆', d: '2027-10-01' }
  ],
  WEAR_PARTS: [
    { id: 'eye', name: '眼镜', icon: '👓', opts: ['圆眼镜', '方眼镜', '椭圆眼镜', '墨镜'] },
    // 头饰互相不冲突（各占一个参数），允许同时戴 2 件
    { id: 'head', name: '头饰', icon: '🎀', multi: 2,
      opts: ['兔兔贴纸', '猫猫贴纸', '蝴蝶结贴纸', '头箍', '单边马尾'] },
    { id: 'hand', name: '手持', icon: '✋', opts: ['双手比耶', '喵喵手~喵~动画', '画笔', '橡皮', '巴菲', '蛋包饭', '点菜按下'] },
    // 「魔爪」「魔爪换色」（mozhua / mozhua2）实测对画面零影响：参数存在但没绑定图形，
    // 和 pengshui 一样属于作者没做完的开关，先撤下，免得点了没反应。
    { id: 'scene', name: '场景', icon: '🐳', opts: ['鲸鱼', '鲸鱼放桌上', '深色桌布', '手机换色', '撤回'] }
  ],
  THEME_DOTS: [
    { n: '原色', c: '#93B7E0' }, { n: '樱花', c: '#F3A9C6' },
    { n: '薄荷', c: '#9EDCC2' }, { n: '夜空', c: '#7E93D6' },
    { n: '紫藤', c: '#C0A2E8' }, { n: '水墨', c: '#B9BCC2' },
    { n: '暖阳', c: '#F0C98A' }, { n: '雪白', c: '#E8EBF0' }
  ],
  WEAR_SHORT: { '喵喵手~喵~动画': '喵喵手', '鲸鱼放桌上': '鲸鱼上桌' },
  THEMES: {
    '原色': '',
    '樱花': 'hue-rotate(-40deg) saturate(1.28) brightness(1.02)',
    '薄荷': 'hue-rotate(62deg) saturate(1.15) brightness(1.03)',
    '夜空': 'hue-rotate(-16deg) saturate(1.25) brightness(.88) contrast(1.1)',
    '紫藤': 'hue-rotate(-72deg) saturate(1.12)',
    '水墨': 'grayscale(1) contrast(1.12) brightness(1.05)',
    '暖阳': 'sepia(.38) saturate(1.35) brightness(1.06)',
    '雪白': 'saturate(.62) brightness(1.14) contrast(1.04)'
  },
  HAPPY_EXP: ['开心兴奋', '星星眼', '爱心眼', '调皮', '脸红', '喵喵手~喵~动画'],
  IDLE_EXP: ['呆呆眼', '问号', '闭眼口水', '晕晕', '情绪花花'],
  SAD_EXP: ['哭', '悲伤', '流汗', '吐魂'],
  EMOTES: ['开心兴奋', '星星眼', '爱心眼', '脸红', '调皮', 'love',
    '吐舌', '心跳', '情绪花花', '感叹号', '生气', '哭', '悲伤', '流汗',
    '吐魂', '呆呆眼', '晕晕', '闭眼口水', '问号', '阴暗', '挤'],
  EXP_SHORT: { '喵喵手~喵~动画': '喵喵手', '鲸鱼放桌上': '鲸鱼上桌' },
  ACTS: [
    { id: 'idle', name: '待机摇曳', loop: true },
    // 下面 5 个是「只用手写 keyframe 曲线」造出来的原生动作（没有任何新贴图）：
    // .motion3.json 本质就是「每个参数一条曲线」，只用模型已有的角度/眉/嘴参数就能做出来，
    // 所以点头/摇头/歪头这类动作既轻又不会有道具残留。
    { id: 'nod', name: '点头', loop: false },
    { id: 'tilt', name: '歪头', loop: false },
    { id: 'shake', name: '摇头', loop: false },
    { id: 'surprise', name: '惊讶', loop: false },
    { id: 'yawn', name: '打哈欠', loop: false },
    { id: 'selfie', name: '自拍', loop: false },
    { id: 'selfieQuick', name: '自拍·快', loop: false },
    { id: 'ketchup', name: '番茄酱', loop: false },
    { id: 'openLid', name: '开瓶盖', loop: false },
    { id: 'bubble', name: '吹泡泡', loop: false },
    { id: 'aidale', name: '锤子敲头', loop: false },
    // splash 恢复上架：姿态用手写曲线（后仰+张嘴），水花由 PIXI 粒子层补，
    // 不再依赖模型里那个没绑图形的空参数 pengshui。
    { id: 'splash', name: '喷水', loop: false }
  ],
  IDLE_SHOWS: ['aidale', 'bubble', 'selfieQuick', 'ketchup', 'openLid', 'nod', 'tilt', 'surprise'],
  TALKS: [
    '今天也要好好休息哦',
    '要不要喝口水？',
    '有事情就写进待办吧',
    '我一直在这儿',
    '记得抬头看看远处',
    '困了就眯一会儿'
  ],
  AFF_LEVELS: [
    { min: 0,  name: '初识',   tip: '还在互相打量' },
    { min: 20, name: '眼熟',   tip: '会主动看你了' },
    { min: 40, name: '亲近',   tip: '愿意凑过来' },
    { min: 60, name: '要好',   tip: '会撒娇了' },
    { min: 80, name: '离不开', tip: '一离开就叫' }
  ],
  TAP_POOL: {
    head: [
      { act: 'selfie', exp: '开心兴奋', say: ['嘿嘿…', '诶嘿！', '头、头发要乱啦', '再摸一下嘛'] },
      { act: 'nod', exp: '开心兴奋', say: ['嗯！', '在听你说呢', '舒服…'] },
      { act: 'tilt', exp: '问号', say: ['嗯？', '摸这里会痒欸'] },
      { act: 'selfieQuick', exp: '星星眼', say: ['眼睛亮晶晶的', '哇——', '你在看我吗'] },
      { act: 'bubble', exp: '调皮', say: ['咕噜咕噜…', '泡泡最好玩了', '噗'] },
      { act: 'openLid', exp: '脸红', say: ['要不要喝一口？', '这个超好喝的', '给你留了半瓶'] },
      // 好感 >= 40（亲近）以后才会抽到：更黏人的反应
      { min: 40, act: 'selfie', exp: '爱心眼', say: ['最喜欢你摸头了', '再摸摸嘛…', '手好暖'] },
      // 好感 >= 60（要好）：撒娇档
      { min: 60, act: 'bubble', exp: '心跳', say: ['再摸一下下就好', '今天格外想黏着你', '不准走哦'] }
    ],
    body: [
      { act: 'ketchup', exp: '脸红', say: ['唔…', '痒痒的', '你在干嘛呀', '别戳我啦'] },
      { act: 'openLid', exp: '问号', say: ['嗯？', '怎么啦', '有事就说嘛'] },
      { act: 'selfie', exp: '生气', say: ['别闹啦', '再戳我要生气了', '哼！'] },
      { act: 'bubble', exp: '吐舌', say: ['略略略', '才不理你', '哼'] },
      { act: 'selfieQuick', exp: '心跳', say: ['突然靠这么近…', '有、有点不好意思'] },
      { min: 40, act: 'ketchup', exp: '脸红', say: ['别、别乱摸…', '这里不行啦', '你你你别碰腰'] },
      { min: 60, act: 'selfieQuick', exp: '爱心眼', say: ['…只准碰一下', '真是拿你没办法'] }
    ],
    cheek: [
      { act: 'tilt', exp: '脸红', say: ['捏、捏脸干嘛啦', '脸颊会红的…', '唔…软软的'] },
      { act: 'selfieQuick', exp: '脸红', say: ['别捏啦…', '好痒…', '脸要被捏圆了'] },
      { min: 40, act: 'tilt', exp: '爱心眼', say: ['只准捏一下下', '哼…拿你没办法'] }
    ]
  },
  WX_NAME: {
    113: '晴', 116: '多云', 119: '阴', 122: '阴天', 143: '薄雾', 149: '烟霾',
    176: '局部有雨', 179: '局部有雪', 182: '局部雨夹雪', 185: '局部冻雨',
    200: '雷阵雨', 227: '风吹雪', 230: '暴风雪', 248: '雾', 260: '冻雾',
    263: '零星毛毛雨', 266: '毛毛雨', 281: '冻雨', 284: '强冻雨',
    293: '零星小雨', 296: '小雨', 299: '间歇中雨', 302: '中雨',
    305: '间歇大雨', 308: '大雨', 311: '小冻雨', 314: '冻雨',
    317: '小雨夹雪', 320: '雨夹雪', 323: '零星小雪', 326: '小雪',
    329: '零星中雪', 332: '中雪', 335: '零星大雪', 338: '大雪',
    350: '冰粒', 353: '小阵雨', 356: '阵雨', 359: '暴雨',
    362: '小阵雨夹雪', 365: '阵雨夹雪', 368: '小阵雪', 371: '阵雪',
    374: '小冰粒', 377: '冰粒', 386: '雷阵雨', 389: '强雷阵雨',
    392: '雷阵雪', 395: '强雷阵雪'
  },
  WX_MAP: [
    { icon: '☀', c: [113] },
    { icon: '⛅', c: [116, 119] },
    { icon: '☁', c: [122] },
    { icon: '🌫', c: [143, 149, 248, 260] },
    { icon: '🌧', c: [176, 263, 266, 281, 284, 293, 296, 299, 302, 305, 308, 311, 314, 353, 356, 359] },
    { icon: '❄', c: [179, 182, 185, 227, 230, 317, 320, 323, 326, 329, 332, 335, 338, 350, 362, 365, 368, 371, 374, 377, 392, 395] },
    { icon: '⛈', c: [200, 386, 389] }
  ],
});

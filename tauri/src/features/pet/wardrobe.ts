// 桌宠换装候选项与主题映射。
// 槽位/选项按 A8Chann/dsh-pet-live2d 的 20 槽位配置移植，全部改用本模型自带的 44 个 exp3 表情
// （都画在模型贴图里、由模型自身网格带着动，不是外部贴片）；纯动作类选项（掏出手机/自拍/泡泡糖）
// 仍走「动作」菜单，不占衣柜槽位。

export interface WearOption {
  value: string; // 存进 data.json wear 的值；多数直接等于 exp3 表情名
  label: string; // 面板显示名
  exprs: string[]; // 该选项要激活的 exp3 表情（可多个，如白魔爪 = 魔爪 + 魔爪换色）
  motion?: string; // 选中时顺手演一次的模型动作（如挤番茄酱）
  setSlots?: Record<string, string>; // 选中时联动设置其它槽位
  clearSlots?: string[]; // 选中时清空其它槽位
  addHead?: string; // 头饰多选里自动补一个（满了优先替换贴纸位）
  removeHead?: string; // 从头饰多选里移除某项
  conflicts?: Array<[string, string]>; // 与其它槽位的互斥项（slot, value），选中时移除对方
}

export interface WearPart {
  id: string;
  name: string;
  icon: string;
  multi?: number;
  noneText?: string;
  opts: WearOption[];
}

export interface ThemeDot {
  n: string;
  c: string;
}

export type WearMap = Record<string, string | string[]>;

function opt(value: string, label: string, extra: Partial<WearOption> = {}): WearOption {
  return { value, label, exprs: [value], ...extra };
}

export const WEAR_PARTS: WearPart[] = [
  {
    id: 'eye',
    name: '眼镜',
    icon: '👓',
    noneText: '不戴',
    opts: [opt('圆眼镜', '圆眼镜'), opt('方眼镜', '方眼镜'), opt('椭圆眼镜', '椭圆眼镜'), opt('墨镜', '墨镜')],
  },
  {
    id: 'head',
    name: '头饰贴纸',
    icon: '🎀',
    multi: 2,
    noneText: '不戴',
    opts: [
      opt('兔兔贴纸', '兔兔贴纸'),
      opt('猫猫贴纸', '猫猫贴纸'),
      opt('蝴蝶结贴纸', '蝴蝶结贴纸'),
      opt('头箍', '头箍'),
      opt('单边马尾', '单边马尾'),
    ],
  },
  {
    id: 'cloth',
    name: '桌布',
    icon: '🧺',
    noneText: '白色',
    opts: [opt('深色桌布', '深色桌布')],
  },
  {
    id: 'claw',
    name: '魔爪',
    icon: '🐾',
    noneText: '无',
    opts: [
      opt('魔爪', '粉魔爪'),
      { value: '白魔爪', label: '白魔爪', exprs: ['魔爪', '魔爪换色'] },
    ],
  },
  {
    id: 'whale',
    name: '鲸鱼',
    icon: '🐳',
    noneText: '无',
    opts: [opt('鲸鱼', '头顶鲸'), opt('鲸鱼放桌上', '放桌上')],
  },
  {
    id: 'desk',
    name: '桌面摆设',
    icon: '🍰',
    noneText: '无',
    opts: [opt('巴菲', '巴菲')],
  },
  {
    id: 'rhand',
    name: '右手',
    icon: '✋',
    noneText: '无',
    opts: [
      opt('喵喵手~喵~动画', '喵喵手', { addHead: '猫猫贴纸' }),
      opt('双手比耶', '双手比耶', { removeHead: '猫猫贴纸' }),
      opt('点菜按下', '写本本', { clearSlots: ['lhand'] }),
      opt('挤', '挤番茄酱', {
        motion: 'ketchup',
        removeHead: '猫猫贴纸',
        setSlots: { lhand: '蛋包饭' },
      }),
    ],
  },
  {
    id: 'lhand',
    name: '左手',
    icon: '🤚',
    noneText: '无',
    opts: [opt('撤回', '撤回'), opt('画笔', '画笔'), opt('橡皮', '橡皮'), opt('蛋包饭', '蛋包饭')],
  },
  {
    id: 'eyes',
    name: '眼部',
    icon: '👀',
    noneText: '默认',
    opts: [
      opt('星星眼', '星星眼'),
      opt('爱心眼', '爱心眼', { setSlots: { heart: 'love' } }),
      opt('呆呆眼', '呆呆眼', { conflicts: [['mood', '开心兴奋'], ['mood', '闭眼口水']] }),
      opt('晕晕', '晕晕', { conflicts: [['mood', '开心兴奋'], ['mood', '闭眼口水'], ['mood', '哭']] }),
      opt('阴暗', '阴暗'),
    ],
  },
  {
    id: 'mood',
    name: '情绪',
    icon: '😊',
    noneText: '平静',
    opts: [
      opt('开心兴奋', '开心兴奋', { conflicts: [['eyes', '呆呆眼'], ['eyes', '晕晕']] }),
      opt('悲伤', '悲伤'),
      opt('哭', '大哭', { conflicts: [['eyes', '晕晕']] }),
      opt('生气', '生气'),
      opt('调皮', '调皮'),
      opt('闭眼口水', '闭眼口水', { conflicts: [['eyes', '呆呆眼'], ['eyes', '晕晕']] }),
      opt('吐魂', '吐魂'),
    ],
  },
  {
    id: 'mouth',
    name: '嘴部',
    icon: '👄',
    noneText: '闭嘴',
    opts: [opt('吐舌', '吐舌')],
  },
  {
    id: 'symbol',
    name: '符号',
    icon: '❗',
    noneText: '无',
    opts: [opt('问号', '问号'), opt('感叹号', '感叹号'), opt('流汗', '流汗')],
  },
  {
    id: 'flower',
    name: '氛围·花花',
    icon: '🌸',
    noneText: '无',
    opts: [opt('情绪花花', '情绪花花')],
  },
  {
    id: 'heartbeat',
    name: '氛围·心跳',
    icon: '💓',
    noneText: '无',
    opts: [opt('心跳', '心跳')],
  },
  {
    id: 'heart',
    name: '氛围·爱心',
    icon: '❤️',
    noneText: '无',
    opts: [opt('love', '冒爱心')],
  },
  {
    id: 'cheek',
    name: '脸红',
    icon: '😳',
    noneText: '否',
    opts: [opt('脸红', '脸红')],
  },
  {
    id: 'other',
    name: '其他',
    icon: '📱',
    noneText: '无',
    opts: [opt('手机换色', '手机换色')],
  },
  {
    id: 'menu',
    name: '点菜',
    icon: '📋',
    noneText: '无',
    opts: [opt('点菜按下', '点菜按下')],
  },
];

export const WEAR_PART_IDS = WEAR_PARTS.map((part) => part.id);

export const THEME_DOTS: ThemeDot[] = [
  { n: '原色', c: '#93B7E0' },
  { n: '樱花', c: '#F3A9C6' },
  { n: '薄荷', c: '#9EDCC2' },
  { n: '夜空', c: '#7E93D6' },
  { n: '紫藤', c: '#C0A2E8' },
  { n: '水墨', c: '#B9BCC2' },
  { n: '暖阳', c: '#F0C98A' },
  { n: '雪白', c: '#E8EBF0' },
];

export const THEMES: Record<string, string> = {
  原色: '',
  樱花: 'hue-rotate(-40deg) saturate(1.28) brightness(1.02)',
  薄荷: 'hue-rotate(62deg) saturate(1.15) brightness(1.03)',
  夜空: 'hue-rotate(-16deg) saturate(1.25) brightness(.88) contrast(1.1)',
  紫藤: 'hue-rotate(-72deg) saturate(1.12)',
  水墨: 'grayscale(1) contrast(1.12) brightness(1.05)',
  暖阳: 'sepia(.38) saturate(1.35) brightness(1.06)',
  雪白: 'saturate(.62) brightness(1.14) contrast(1.04)',
};

const STICKER_ITEMS = ['兔兔贴纸', '猫猫贴纸', '蝴蝶结贴纸'];

export function wearLabel(value: string): string {
  for (const part of WEAR_PARTS) {
    const hit = part.opts.find((o) => o.value === value);
    if (hit) return hit.label;
  }
  return value;
}

export function findWearPart(partId: string): WearPart | undefined {
  return WEAR_PARTS.find((p) => p.id === partId);
}

export function findWearOption(partId: string, value: string): WearOption | undefined {
  return findWearPart(partId)?.opts.find((o) => o.value === value);
}

// 单个部位是否已选中某选项
export function isWearSelected(wear: WearMap, partId: string, optValue: string): boolean {
  const raw = wear[partId];
  if (Array.isArray(raw)) return raw.includes(optValue);
  return raw === optValue;
}

function removeValue(wear: WearMap, partId: string, value: string) {
  const raw = wear[partId];
  if (Array.isArray(raw)) wear[partId] = raw.filter((v) => v !== value);
  else if (raw === value) wear[partId] = '';
}

function addHeadOption(wear: WearMap, value: string) {
  const raw = wear.head;
  const list = Array.isArray(raw) ? [...raw] : raw ? [String(raw)] : [];
  if (list.includes(value)) return;
  const stickerSlot = list.findIndex((v) => STICKER_ITEMS.includes(v));
  if (value !== '猫猫贴纸' && STICKER_ITEMS.includes(value)) {
    // 多选头饰里贴纸互斥
    const old = list.findIndex((v) => STICKER_ITEMS.includes(v));
    if (old >= 0) list.splice(old, 1);
  } else if (stickerSlot >= 0) {
    list.splice(stickerSlot, 1);
  }
  list.push(value);
  while (list.length > 2) list.shift();
  wear.head = list;
}

// 选中某选项时施加联动（联动只增不减用户无关槽位；互斥/清空按配置执行）
function applyOptionEffects(wear: WearMap, optValue: string) {
  const found = WEAR_PARTS.flatMap((p) => p.opts.map((o) => ({ partId: p.id, o }))).find(
    ({ o }) => o.value === optValue,
  );
  if (!found) return;
  const { o } = found;
  for (const [slot, value] of o.conflicts || []) removeValue(wear, slot, value);
  for (const slot of o.clearSlots || []) wear[slot] = slot === 'head' ? [] : '';
  for (const [slot, value] of Object.entries(o.setSlots || {})) wear[slot] = value;
  if (o.removeHead) removeValue(wear, 'head', o.removeHead);
  if (o.addHead) addHeadOption(wear, o.addHead);
}

// 面板点选：已选再点取消，未选则选中并触发联动
export function toggleWearOption(wear: WearMap, part: WearPart, option: WearOption): WearMap {
  const next: WearMap = { ...wear };
  if (Array.isArray(next[part.id])) next[part.id] = [...(next[part.id] as string[])];
  if (isWearSelected(wear, part.id, option.value)) {
    removeValue(next, part.id, option.value);
    return next;
  }
  applyOptionEffects(next, option.value);
  if (part.multi) {
    addHeadOption(next, option.value);
  } else {
    next[part.id] = option.value;
  }
  return next;
}

function chance(p: number): boolean {
  return Math.random() < p;
}

function pickOne<T>(arr: T[]): T {
  return arr[Math.floor(Math.random() * arr.length)];
}

// 自动换装只换这些配件/表情槽位；场景类（桌布/魔爪/鲸鱼/桌面/手机/点菜）与主题色保持用户手选，
// 当时主题色里有些颜色不好看，所以默认不动。
const AUTO_DICE: Array<[string, number]> = [
  ['head', 0.72],
  ['rhand', 0.55],
  ['lhand', 0.4],
  ['mouth', 0.16],
  ['symbol', 0.16],
  ['flower', 0.2],
  ['heartbeat', 0.14],
  ['heart', 0.16],
  ['cheek', 0.22],
  ['mood', 0.42],
  ['eyes', 0.32],
  ['eye', 0.4],
];

// 每天早上自动挑一套搭配（全部来自模型自带配件/表情）
export function randomOutfit(current?: WearMap): { wear: WearMap } {
  const wear: WearMap = { ...(current || {}) };
  for (const [slot, p] of AUTO_DICE) {
    const part = findWearPart(slot);
    if (!part) continue;
    wear[slot] = part.multi ? [] : '';
    if (!chance(p)) continue;
    if (slot === 'head') {
      const count = chance(0.4) ? 2 : 1;
      const pool = [...part.opts];
      for (let i = 0; i < count && pool.length; i++) {
        const idx = Math.floor(Math.random() * pool.length);
        Object.assign(wear, toggleWearOption(wear, part, pool.splice(idx, 1)[0]));
      }
    } else {
      Object.assign(wear, toggleWearOption(wear, part, pickOne(part.opts)));
    }
  }
  return { wear };
}

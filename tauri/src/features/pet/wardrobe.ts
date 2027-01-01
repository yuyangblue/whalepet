// 桌宠换装候选项与主题映射（从旧应用 data.js 移植，保持与 data.json 的 wear/theme 一致）。
export interface WearPart {
  id: string;
  name: string;
  icon: string;
  multi?: number;
  opts: string[];
}

export interface ThemeDot {
  n: string;
  c: string;
}

export type WearMap = Record<string, string | string[]>;

export const WEAR_PARTS: WearPart[] = [
  { id: 'eye', name: '眼镜', icon: '👓', opts: ['圆眼镜', '方眼镜', '椭圆眼镜', '墨镜'] },
  {
    id: 'head',
    name: '头饰',
    icon: '🎀',
    multi: 2,
    opts: ['兔兔贴纸', '猫猫贴纸', '蝴蝶结贴纸', '头箍', '单边马尾'],
  },
  {
    id: 'hand',
    name: '手持',
    icon: '✋',
    opts: ['双手比耶', '喵喵手~喵~动画', '画笔', '橡皮', '巴菲', '蛋包饭', '点菜按下'],
  },
  {
    id: 'scene',
    name: '场景',
    icon: '🐳',
    opts: ['鲸鱼', '鲸鱼放桌上', '深色桌布', '手机换色', '撤回'],
  },
  { id: 'extra', name: '新衣服', icon: '🧣', opts: ['红围巾', '金领结'] },
];

// 自己画的新衣服：透明 PNG 贴片叠在模型上，x/y/w 是相对模型包围盒的比例
// （挂点已按坐姿+桌子的实际布局调好；场景类和主题色不受自动换装影响）
export interface ExtraOutfit {
  id: string;
  src: string;
  x: number;
  y: number;
  w: number;
  ax?: number;
  ay?: number;
}

export const EXTRA_OUTFITS: ExtraOutfit[] = [
  { id: '红围巾', src: '/live2d/outfits/scarf.png', x: 0.5, y: 0.49, w: 0.38, ax: 0.5, ay: 0 },
  { id: '金领结', src: '/live2d/outfits/bow.png', x: 0.5, y: 0.6, w: 0.12, ax: 0.5, ay: 0.5 },
];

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

export const WEAR_SHORT: Record<string, string> = {
  '喵喵手~喵~动画': '喵喵手',
  鲸鱼放桌上: '鲸鱼上桌',
};

export function wearLabel(value: string): string {
  return WEAR_SHORT[value] || value;
}

// 单个部位是否已选中某选项
export function isWearSelected(wear: WearMap, partId: string, opt: string): boolean {
  const raw = wear[partId];
  if (Array.isArray(raw)) return raw.includes(opt);
  return raw === opt;
}

function chance(p: number): boolean {
  return Math.random() < p;
}

function pickOne<T>(arr: T[]): T {
  return arr[Math.floor(Math.random() * arr.length)];
}

function pickSome(arr: string[], count: number): string[] {
  const pool = [...arr];
  const out: string[] = [];
  while (out.length < count && pool.length) {
    out.push(pool.splice(Math.floor(Math.random() * pool.length), 1)[0]);
  }
  return out;
}

// 每天早上自动挑一套搭配：眼镜多半不戴、头饰 0-2 个、手持看心情、新衣服看缘分；
// 场景和主题色保持用户自己选的（有些主题色不太好看，默认不动）。
export function randomOutfit(current?: WearMap): { wear: WearMap } {
  const wear: WearMap = { ...(current || {}) };
  wear.eye = chance(0.42) ? pickOne(WEAR_PARTS[0].opts) : '';
  wear.head = chance(0.72) ? pickSome(WEAR_PARTS[1].opts, chance(0.4) ? 2 : 1) : [];
  wear.hand = chance(0.62) ? pickOne(WEAR_PARTS[2].opts) : '';
  wear.extra = chance(0.55) ? pickOne(EXTRA_OUTFITS).id : '';
  return { wear };
}

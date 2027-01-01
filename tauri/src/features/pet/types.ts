export interface PetMood {
  joy: number;
  arousal: number;
  intimacy: number;
  trust: number;
  label: string;
  stage: string;
}

export interface PetAffinity {
  value: number;
  level: string;
  tip: string;
}

export interface PetWearItem {
  part: string;
  value: string;
}

export interface PetAction {
  id: string;
  name: string;
  loop: boolean;
}

export interface PetUsageDay {
  date: string;
  prompt: number;
  completion: number;
  total: number;
  cached: number;
  cacheHitRate: number;
  calls: number;
  cost: number;
  unpricedCalls: number;
}

export interface PetUsage {
  ok: true;
  date: string;
  prompt: number;
  completion: number;
  total: number;
  cached: number;
  cacheHitRate: number;
  calls: number;
  cost: number;
  priceKnown: boolean;
  unpricedCalls: number;
  week?: Record<string, number>;
  days?: PetUsageDay[];
  err?: string;
}

export interface PetStatus {
  ok: true;
  readOnly: true;
  version: number;
  character: {
    name: string;
    modelName: string;
    modelId: string;
    source: string;
  };
  appearance: {
    skin: string;
    theme: string;
    uiTheme: string;
    wear: PetWearItem[];
  };
  state: {
    mood: PetMood;
    affinity: PetAffinity;
  };
  settings: {
    zoom: number;
    companion: {
      mode: string;
      quietStart: string;
      quietEnd: string;
      quietNow: boolean;
    };
  };
  window: {
    pin: boolean;
    collapsed: boolean;
    width: number;
    height: number;
  };
  actions: PetAction[];
  expressionCount: number;
  manifestError?: string;
  windowError?: string;
}

export interface Wardrobe {
  ok: true;
  wear: Record<string, string | string[]>;
  theme: string;
  uiTheme: string;
  autoDress?: boolean;
  autoDressDate?: string;
}

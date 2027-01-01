import { getJson, postJson } from '../../shared/api';
import type { PetStatus, PetUsage, Wardrobe } from './types';

export async function fetchPetStatus(): Promise<PetStatus> {
  const status = await getJson<PetStatus>('/api/pet/status');
  if (!status?.ok || !status.character || !status.state) {
    throw new Error('桌宠状态格式异常');
  }
  return status;
}

export async function fetchPetUsage(): Promise<PetUsage> {
  return getJson<PetUsage>('/api/pet/usage');
}

export interface WardrobePatch {
  wear?: Record<string, string | string[]>;
  theme?: string;
  uiTheme?: string;
  autoDress?: boolean;
  autoDressDate?: string;
}

export async function fetchWardrobe(): Promise<Wardrobe> {
  return getJson<Wardrobe>('/api/pet/wardrobe');
}

export async function saveWardrobe(patch: WardrobePatch): Promise<Wardrobe> {
  return postJson<Wardrobe>('/api/pet/wardrobe', patch);
}

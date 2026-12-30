<script setup lang="ts">
import { ref } from 'vue';
import {
  endStudyFocus,
  fetchStudyFocus,
  focusDecide,
  focusPause,
  playSound,
  focusResultSave,
  focusResume,
  startStudyFocus,
  uploadFocusImage,
} from './api';
import type { StudyFocus } from './types';

const emit = defineEmits<{ (e: 'refresh'): void }>();

interface ImageRef {
  file?: string;
  name?: string;
  mime?: string;
}

const focus = ref<StudyFocus | null>(null);
const ended = ref<Record<string, unknown> | null>(null);
const today = ref<{ rounds?: number; mins?: number; week?: number }>({});
const focusBusy = ref(false);
const resultText = ref('');
const resultImages = ref<ImageRef[]>([]);
const uploading = ref(false);
const writeMessage = ref('');
const writeError = ref('');

function str(v: unknown): string {
  return String(v ?? '');
}

function endedAt(): number {
  return Number(ended.value?.recAt ?? 0) || Number(ended.value?.at ?? 0) || 0;
}

function imgSrc(image: ImageRef): string {
  const file = str(image.file);
  return file ? `/api/study/media/${file}` : '';
}

function syncResultFromEnded() {
  const e = ended.value;
  if (!e) {
    resultText.value = '';
    resultImages.value = [];
    return;
  }
  const result = (e.result && typeof e.result === 'object' ? e.result : {}) as {
    text?: string;
    images?: ImageRef[];
  };
  resultText.value = str(result.text);
  resultImages.value = Array.isArray(result.images) ? result.images.slice() : [];
}

async function load() {
  try {
    const s = await fetchStudyFocus();
    focus.value = s.focus || null;
    ended.value = (s.ended as Record<string, unknown> | null) || null;
    today.value = s.focusToday || {};
    syncResultFromEnded();
  } catch {
    // 读取失败保持当前状态
  }
}

async function toggleFocusPause() {
  if (!focus.value || focusBusy.value) return;
  focusBusy.value = true;
  try {
    if (focus.value.status === 'paused') {
      await focusResume(focus.value.at);
    } else {
      await focusPause(focus.value.at);
    }
    emit('refresh');
  } catch {
    // 暂停/继续失败静默
  } finally {
    focusBusy.value = false;
  }
}

async function startFocus() {
  if (focusBusy.value) return;
  focusBusy.value = true;
  writeError.value = '';
  try {
    const result = await startStudyFocus(25);
    if (!result.ok) throw new Error(result.err || '开始专注失败');
    writeMessage.value = result.summary || '专注开始了';
    emit('refresh');
  } catch (reason) {
    writeError.value = reason instanceof Error ? reason.message : '开始专注失败';
  } finally {
    focusBusy.value = false;
  }
}

async function endFocus() {
  if (focusBusy.value || !focus.value) return;
  focusBusy.value = true;
  writeError.value = '';
  try {
    const result = await endStudyFocus(focus.value.at);
    if (!result.ok) throw new Error(result.err || '结束专注失败');
    playSound('focus');
    writeMessage.value = result.summary || '专注已结束';
    emit('refresh');
  } catch (reason) {
    writeError.value = reason instanceof Error ? reason.message : '结束专注失败';
  } finally {
    focusBusy.value = false;
  }
}

async function onPickImages(event: Event) {
  const input = event.target as HTMLInputElement;
  const files = input.files ? Array.from(input.files) : [];
  if (!files.length) return;
  uploading.value = true;
  writeError.value = '';
  try {
    for (const file of files) {
      if (!/^image\//.test(file.type)) continue;
      if (resultImages.value.length >= 6) break;
      const dataUrl = await new Promise<string>((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(String(reader.result || ''));
        reader.onerror = () => reject(new Error('读取图片失败'));
        reader.readAsDataURL(file);
      });
      const up = await uploadFocusImage(file.name || 'image', dataUrl);
      if (up.ok && up.image) resultImages.value.push(up.image);
      else writeError.value = up.err || '图片上传失败';
    }
  } catch (reason) {
    writeError.value = reason instanceof Error ? reason.message : '图片上传失败';
  } finally {
    uploading.value = false;
    input.value = '';
  }
}

function removeImage(index: number) {
  resultImages.value.splice(index, 1);
}

async function persistResult(): Promise<boolean> {
  const at = endedAt();
  if (!at) return false;
  const res = await focusResultSave(at, resultText.value.trim(), resultImages.value);
  return Boolean(res.ok);
}

async function saveResult() {
  writeMessage.value = '';
  writeError.value = '';
  try {
    const ok = await persistResult();
    if (!ok) throw new Error('保存成果失败');
    writeMessage.value = '成果已保存';
    await load();
  } catch (reason) {
    writeError.value = reason instanceof Error ? reason.message : '保存成果失败';
  }
}

async function decide(action: 'done' | 'again' | 'later') {
  const at = endedAt();
  if (!at) return;
  focusBusy.value = true;
  writeError.value = '';
  try {
    await persistResult();
    const res = await focusDecide(action, at);
    if (!res.ok) throw new Error(res.err || '操作失败');
    emit('refresh');
  } catch (reason) {
    writeError.value = reason instanceof Error ? reason.message : '操作失败';
  } finally {
    focusBusy.value = false;
  }
}

void load();

defineExpose({ reload: load });
</script>

<template>
  <section class="panel focus-write-panel">
    <div class="panel-title">
      <div>
        <h2>专注</h2>
        <p>开始一段专注；结束后记录成果并决定下一步。今天 {{ today.rounds || 0 }} 轮 · {{ today.mins || 0 }} 分钟 · 本周 {{ today.week || 0 }} 分钟。</p>
      </div>
      <span class="reminder-count">{{ focus ? (focus.status === 'paused' ? '已暂停' : '进行中') : (ended ? '待决定' : '未开始') }}</span>
    </div>
    <div class="focus-write-row">
      <div class="focus-copy">
        <strong>{{ focus?.todo || '自由专注' }}</strong>
        <small>
          {{ focus ? (focus.mode === 'countup' ? '正计时' : `${focus.minutes || 25} 分钟`) : '准备一段不被打断的时间' }}
        </small>
      </div>
      <button v-if="!focus" type="button" :disabled="focusBusy" @click="startFocus">
        {{ focusBusy ? '开始中…' : '开始 25 分钟' }}
      </button>
      <template v-else>
        <button type="button" :disabled="focusBusy" @click="toggleFocusPause">
          {{ focus.status === 'paused' ? '继续' : '暂停' }}
        </button>
        <button type="button" :disabled="focusBusy" @click="endFocus">
          {{ focusBusy ? '结束中…' : '结束专注' }}
        </button>
      </template>
    </div>
    <p v-if="writeMessage" class="write-ok">{{ writeMessage }}</p>
    <p v-if="writeError" class="inline-error">{{ writeError }}</p>

    <div v-if="ended && !focus" class="focus-ended" style="margin-top: 10px; border-top: 1px dashed var(--line, #444); padding-top: 10px">
      <div class="panel-title">
        <div>
          <h3>本轮专注结束</h3>
          <p>{{ str(ended.todo) || '自由专注' }} · {{ str(ended.mins) }} 分钟 · 记录成果并决定下一步。</p>
        </div>
      </div>
      <textarea v-model="resultText" rows="2" placeholder="本次成果 / 心得（可选）" style="width: 100%; box-sizing: border-box" />
      <div style="margin-top: 6px; display: flex; align-items: center; gap: 8px; flex-wrap: wrap">
        <input type="file" accept="image/*" multiple :disabled="uploading" @change="onPickImages" />
        <span v-if="uploading" class="muted">上传中…</span>
      </div>
      <div v-if="resultImages.length" class="fx-thumbs" style="display: flex; gap: 8px; flex-wrap: wrap; margin-top: 6px">
        <div v-for="(img, i) in resultImages" :key="i" style="position: relative">
          <img :src="imgSrc(img)" :alt="img.name || '成果图片'" style="max-width: 120px; max-height: 120px; border-radius: 6px" />
          <button type="button" class="mini-btn" style="position: absolute; top: -6px; right: -6px" @click="removeImage(i)">×</button>
        </div>
      </div>
      <div class="todo-row-actions" style="margin-top: 8px">
        <button type="button" class="mini-btn" @click="saveResult">保存成果</button>
        <button type="button" class="mini-btn" :disabled="focusBusy" @click="decide('done')">完成</button>
        <button type="button" class="mini-btn" :disabled="focusBusy" @click="decide('again')">再来一轮</button>
        <button type="button" class="mini-btn" :disabled="focusBusy" @click="decide('later')">等下再说</button>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import { dueAdd, dueDelete, fetchStudyDues } from '../study/api';
import './compact-mini.css';

interface DueItem {
  id: string;
  name: string;
  date: string;
}

const items = ref<DueItem[]>([]);
const name = ref('');
const date = ref('');
const detailId = ref('');

function validDate(ds: string): Date | null {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(ds)) return null;
  const d = new Date(`${ds}T00:00:00`);
  return isNaN(d.getTime()) ? null : d;
}
function daysTo(ds: string): number {
  const t = new Date();
  t.setHours(0, 0, 0, 0);
  const x = validDate(ds);
  if (!x) return 0;
  return Math.round((x.getTime() - t.getTime()) / 86400000);
}
function daysText(diff: number): string {
  if (diff === 0) return '就是今天';
  return diff > 0 ? `还有 ${diff} 天` : `已过 ${-diff} 天`;
}
const WD = ['日', '一', '二', '三', '四', '五', '六'];
function dateLabel(ds: string): string {
  const d = validDate(ds);
  if (!d) return ds;
  return `${d.getFullYear()}年${d.getMonth() + 1}月${d.getDate()}日 周${WD[d.getDay()]}`;
}
function lunarOf(ds: string): string {
  const w = window as unknown as { Solar?: any; Lunar?: any };
  const d = validDate(ds);
  if (!d || !w.Solar || !w.Lunar) return '';
  try {
    const solar = w.Solar.fromYmd(d.getFullYear(), d.getMonth() + 1, d.getDate());
    const lu = w.Lunar.fromSolar(solar);
    const parts: string[] = [];
    [...(solar.getFestivals() || []), ...(lu.getFestivals() || [])].forEach((x: string) => {
      if (x) parts.push(x);
    });
    const jq = lu.getJieQi();
    if (jq) parts.push(jq);
    return '农历' + lu.getMonthInChinese() + '月' + lu.getDayInChinese()
      + (parts.length ? ' · ' + parts.join(' · ') : '');
  } catch {
    return '';
  }
}

const sorted = computed(() => items.value.slice().sort((a, b) => {
  const da = daysTo(a.date);
  const db = daysTo(b.date);
  const fa = da >= 0;
  const fb = db >= 0;
  if (fa !== fb) return fa ? -1 : 1;
  if (fa) return da - db;
  return Math.abs(da) - Math.abs(db);
}));
const featured = computed(() => sorted.value[0] || null);
const others = computed(() => sorted.value.slice(1));
const detail = computed(() => items.value.find((it) => it.id === detailId.value) || null);

function openDetail(it: DueItem) {
  detailId.value = it.id;
}
async function load() {
  try {
    const res = await fetchStudyDues();
    const raw = (res.items || []) as Array<Record<string, unknown>>;
    items.value = raw.map((it) => ({
      id: String(it.id ?? ''),
      name: String(it.name ?? ''),
      date: String(it.date ?? '').slice(0, 10),
    }));
    if (detailId.value && !items.value.some((it) => it.id === detailId.value)) {
      detailId.value = '';
    }
  } catch {
    // 读取失败保持空
  }
}
async function add() {
  const n = name.value.trim();
  if (!n || !date.value) return;
  try {
    await dueAdd(n, date.value);
    name.value = '';
    date.value = '';
    await load();
  } catch {
    // 添加失败静默
  }
}
async function del(it: DueItem) {
  if (!it.id) return;
  try {
    await dueDelete(it.id);
    if (detailId.value === it.id) detailId.value = '';
    await load();
  } catch {
    // 删除失败静默
  }
}
onMounted(load);
defineExpose({ reload: load });
</script>

<template>
  <div class="mini-page due-mini">
    <template v-if="detail">
      <div class="due-detail-head">
        <button class="due-back" type="button" @click="detailId = ''">‹ 返回倒数日</button>
        <button class="due-del" type="button" @click="del(detail)">删除</button>
      </div>
      <div class="due-detail">
        <span class="due-tag">倒数日详情</span>
        <h3>{{ detail.name || '未命名倒数日' }}</h3>
        <div
          class="due-days"
          :class="{ soon: daysTo(detail.date) >= 0, past: daysTo(detail.date) < 0 }"
        >
          <b>{{ Math.abs(daysTo(detail.date)) }}</b>
          <span>{{ daysTo(detail.date) === 0 ? '天 · 就是今天' : daysTo(detail.date) > 0 ? '天后' : '天前' }}</span>
        </div>
        <div class="due-meta">
          <div><label>目标日期</label><span>{{ dateLabel(detail.date) }}</span></div>
          <div><label>状态</label><span>{{ daysText(daysTo(detail.date)) }}</span></div>
          <div v-if="lunarOf(detail.date)"><label>农历</label><span>{{ lunarOf(detail.date) }}</span></div>
        </div>
      </div>
    </template>
    <template v-else>
      <div class="mini-list due-list">
        <template v-if="featured">
          <button type="button" class="due-featured" :class="{ today: daysTo(featured.date) === 0, past: daysTo(featured.date) < 0 }" @click="openDetail(featured)">
            <span class="df-label">最近的倒数日</span>
            <b class="df-name">{{ featured.name || '未命名倒数日' }}</b>
            <span class="df-days"><strong>{{ Math.abs(daysTo(featured.date)) }}</strong> 天</span>
            <span class="df-meta">{{ daysText(daysTo(featured.date)) }} · {{ dateLabel(featured.date) }}</span>
            <span class="df-arrow">查看详情 ›</span>
          </button>
          <template v-if="others.length">
            <div class="due-sub">其他倒数日 · {{ others.length }}</div>
            <button
              v-for="it in others"
              :key="it.id"
              type="button"
              class="due-row"
              @click="openDetail(it)"
            >
              <span class="due-row-name">{{ it.name || '未命名倒数日' }}</span>
              <span class="due-row-meta" :class="{ past: daysTo(it.date) < 0 }">{{ daysText(daysTo(it.date)) }}</span>
              <span class="due-row-date">{{ it.date.slice(5) }}</span>
            </button>
          </template>
        </template>
        <div v-else class="mini-empty">还没有倒数日，下面加一个吧</div>
      </div>
      <div class="mini-add">
        <input v-model="name" class="r" placeholder="倒数日名称" @keyup.enter="add" />
        <input v-model="date" type="date" />
        <button type="button" @click="add">＋</button>
      </div>
    </template>
  </div>
</template>

<style scoped>
.due-list { gap: 5px; }
.due-featured {
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 2px;
  width: 100%;
  padding: 12px 13px;
  border-radius: 14px;
  border: 1.5px solid rgba(110, 138, 212, .28);
  background: linear-gradient(140deg, #eef4ff 0%, #f8fbff 55%, #fffaf0 100%);
  box-shadow: 0 6px 16px -10px rgba(59, 94, 168, .45);
  color: #22335c;
  cursor: pointer;
  font: inherit;
  text-align: left;
}
.due-featured.today { border-color: rgba(229, 138, 156, .5); background: linear-gradient(140deg, #fff0f3, #fff9fb); }
.due-featured.past { border-color: rgba(40, 106, 132, .14); background: linear-gradient(140deg, #f3f6fa, #fcfdff); }
.due-featured:hover { transform: translateY(-1px); box-shadow: 0 8px 18px -10px rgba(59, 94, 168, .5); }
.due-featured .df-label { font-size: 9.5px; letter-spacing: .6px; color: #7a88a6; }
.due-featured .df-name { font-size: 14.5px; color: #2c498b; line-height: 1.35; overflow-wrap: anywhere; }
.due-featured .df-days {
  position: absolute;
  top: 8px;
  right: 12px;
  display: flex;
  align-items: baseline;
  gap: 2px;
  color: #3b5ea8;
}
.due-featured.past .df-days { color: #7a88a6; }
.due-featured.today .df-days { color: #c9503e; }
.due-featured .df-days strong { font-size: 26px; line-height: 1; font-variant-numeric: tabular-nums; }
.due-featured .df-days span { font-size: 10px; }
.due-featured .df-meta { margin-top: 2px; font-size: 10.5px; color: #6b7a9c; line-height: 1.4; }
.due-featured .df-arrow { margin-top: 5px; font-size: 10px; color: #3b5ea8; }
.due-sub { margin: 3px 2px 1px; font-size: 10px; color: #8491b1; letter-spacing: .3px; }
.due-row {
  display: flex;
  align-items: center;
  gap: 7px;
  width: 100%;
  padding: 7px 9px;
  border-radius: 9px;
  border: 1px solid rgba(34, 51, 92, .08);
  background: rgba(255, 255, 255, .78);
  font: inherit;
  color: #3c4e75;
  cursor: pointer;
  text-align: left;
}
.due-row:hover { background: #eef4ff; border-color: rgba(110, 138, 212, .28); }
.due-row-name { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 12px; }
.due-row-meta { flex: none; font-size: 10px; color: #3b5ea8; white-space: nowrap; }
.due-row-meta.past { color: #8491b1; }
.due-row-date { flex: none; font-size: 10px; color: #9aa3b8; white-space: nowrap; }
.due-detail-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 6px; flex: none; }
.due-back, .due-del {
  border: 1px solid rgba(40, 106, 132, .16);
  border-radius: 8px;
  background: rgba(255, 255, 255, .75);
  color: #507184;
  cursor: pointer;
  font: inherit;
  font-size: 10.5px;
  padding: 3px 9px;
}
.due-del { color: #b65468; border-color: rgba(229, 138, 156, .4); }
.due-detail {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 12px 13px;
  border-radius: 14px;
  border: 1.5px solid rgba(110, 138, 212, .22);
  background: linear-gradient(150deg, #f5f9ff, #fffdf8);
}
.due-detail .due-tag { font-size: 9.5px; letter-spacing: .6px; color: #7a88a6; }
.due-detail h3 { margin: 0; font-size: 16px; color: #2c498b; line-height: 1.35; overflow-wrap: anywhere; }
.due-detail .due-days { display: flex; align-items: baseline; gap: 4px; color: #3b5ea8; }
.due-detail .due-days.past { color: #7a88a6; }
.due-detail .due-days.soon { color: #3b5ea8; }
.due-detail .due-days b { font-size: 34px; line-height: 1; font-variant-numeric: tabular-nums; }
.due-detail .due-days span { font-size: 11px; }
.due-meta { display: grid; gap: 6px; margin-top: 2px; padding-top: 8px; border-top: 1px dashed rgba(34, 51, 92, .12); }
.due-meta > div { display: flex; align-items: baseline; gap: 8px; font-size: 11.5px; color: #3c4e75; }
.due-meta label { flex: none; width: 56px; font-size: 10px; color: #8491b1; }
.due-meta span { flex: 1; min-width: 0; overflow-wrap: anywhere; }
</style>

import ChatView from './chat/ChatView.vue';
import MemoryView from './memory/MemoryView.vue';
import PetView from './pet/PetView.vue';
import PluginsView from './plugins/PluginsView.vue';
import QQView from './qq/QQView.vue';
import SettingsView from './settings/SettingsView.vue';
import StudyView from './study/StudyView.vue';

export const FEATURES = [
  { id: 'chat', title: '聊天', caption: '对话与记忆', component: ChatView },
  { id: 'study', title: '学习', caption: '星海手账总览', component: StudyView },
  { id: 'memory', title: '记忆', caption: '画像与记忆', component: MemoryView },
  { id: 'plugins', title: '插件', caption: '邮箱 / 签到 / 工具', component: PluginsView },
  { id: 'qq', title: 'QQ', caption: '登录 · 消息 · 表情', component: QQView },
  { id: 'pet', title: '桌宠', caption: '模型与动作', component: PetView },
  { id: 'settings', title: '设置', caption: '模型 · 陪伴 · 更新', component: SettingsView },
] as const;

export type FeatureId = (typeof FEATURES)[number]['id'];

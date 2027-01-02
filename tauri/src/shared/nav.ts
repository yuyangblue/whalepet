/* 主窗内跨页面跳转：比如聊天页的「去设置」链接。App.vue 监听事件切页。 */
export interface FeatureNavDetail {
  id: string;
  anchor?: string;
}

let pendingAnchor = '';

export function openFeature(id: string, anchor = ''): void {
  pendingAnchor = anchor;
  window.dispatchEvent(
    new CustomEvent<FeatureNavDetail>('whalepet:open-feature', { detail: { id, anchor } }),
  );
}

export function takeFeatureAnchor(id: string): string {
  if (!pendingAnchor) return '';
  const anchor = pendingAnchor;
  pendingAnchor = '';
  void id;
  return anchor;
}

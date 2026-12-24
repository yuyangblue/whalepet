/* 鲸鱼娘 · 星海手账 —— 兼容入口。
 * v268 起脚本已拆分为 ES Modules，正式入口为 study/main.js（study.html 直接加载）。
 * askToken / study-token 鉴权逻辑分别位于 study/ui.js 与 study/state.js。
 */
import('./study/main.js');

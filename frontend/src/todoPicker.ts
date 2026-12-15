import { ref } from 'vue'

/** 两个待办表单共用一个日期弹层，同一时刻只允许一个 Teleport 渲染。 */
export const pickerOwner = ref<number | null>(null)
let seq = 0
export const nextPickerId = () => ++seq

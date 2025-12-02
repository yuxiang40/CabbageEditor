<template>
  <div
    class="titlebar flex items-center w-full p-2 justify-between cursor-move select-none"
    :class="extraClass"
    @pointerdown="onPointerDown"
    @pointermove="onPointerMove"
    @pointerup="onPointerUp"
    @pointercancel="onPointerUp"
    @lostpointercapture="onPointerUp"
    style="touch-action: none; -webkit-user-select: none; user-select: none;"
  >
    <div class="text-white font-medium w-auto whitespace-nowrap">{{ title }}</div>
    <div class="flex w-full space-x-2 justify-end">
      <!-- 可插入其他 action -->
      <slot name="actions"></slot>

      <!-- 仅保留一个 浮动/停靠 切换按钮 + 关闭按钮 -->
      <div class="flex items-center space-x-1">
        <!-- toggle floating -->
        <button @pointerdown.stop @click.stop="onToggleFloat"
                title="切换浮动/停靠"
                class="px-2 py-1 bg-gray-700 hover:bg-gray-600 text-white text-sm rounded transition-colors duration-200">
          ⤢
        </button>

        <button @pointerdown.stop @click.stop="onClose"
                class="px-2 py-1 bg-gray-700 hover:bg-gray-600 text-white text-sm rounded transition-colors duration-200">
          ×
        </button>
      </div>
    </div>
  </div>
</template>

<script setup>
import {defineProps, defineEmits} from 'vue';
import {useDragResize} from '@/components/ui/DragTitleBar.js';

const props = defineProps({
  title: { type: String, default: '' },
  extraClass: { type: String, default: '' }
});

// 新增事件：toggleFloat（仅保留此事件）
const emit = defineEmits(['close', 'toggleFloat']);

const { dragState, onDrag, stopDrag, isFloating } = useDragResize();

/**
 * DockTitleBar 使用 Pointer Capture 模式:
 * - 在 pointerdown 时捕获指针
 * - 所有后续 pointermove 事件都会发送到这个元素
 * - 无需使用 document 事件监听器
 * 
 * 注意：这里不调用 startDrag()，因为 startDrag 会添加 document 事件监听器。
 * 我们直接设置 isDragging 状态，并使用 Pointer Capture 来跟踪拖拽。
 */

function onPointerDown(e) {
  if (e.button !== 0) return;
  
  // 捕获指针
  try { 
    e.currentTarget.setPointerCapture && e.currentTarget.setPointerCapture(e.pointerId); 
  } catch(_) {}
  
  // 设置拖拽状态（不调用 startDrag 以避免添加 document 事件）
  dragState.value.isDragging = true;
  dragState.value.startX = e.clientX;
  dragState.value.startY = e.clientY;
  
  // 触发 dockBridge 的开始拖拽
  if (window.dockBridge && typeof window.dockBridge.start_drag === 'function') {
    try {
      window.dockBridge.start_drag(Math.floor(e.clientX), Math.floor(e.clientY));
    } catch (err) { /* ignore */ }
  } else {
    // 兼容旧路径
    if (!isFloating.value) {
      isFloating.value = true;
      const routename = window.__dockRouteName;
      const app = window.appService;
      if (routename && app && typeof app.send_message_to_dock === 'function') {
        try {
          app.send_message_to_dock(routename, JSON.stringify({ event: 'float', routename, isFloating: true }));
        } catch (err) { /* ignore */ }
      }
    }
  }
  
  e.preventDefault();
}

function onPointerMove(e) {
  onDrag(e);
}

function onPointerUp(e) {
  try { 
    e.currentTarget.releasePointerCapture && e.currentTarget.releasePointerCapture(e.pointerId); 
  } catch(_) {}
  stopDrag(e);
}

function onToggleFloat() {
  try { emit('toggleFloat'); } catch (_) {}
}

function onClose() {
  emit('close');
}
</script>

<style scoped>
 /* ...existing style... */
</style>

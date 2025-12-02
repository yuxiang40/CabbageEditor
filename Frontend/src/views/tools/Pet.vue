<template>
  <div class="flex h-[50px] w-[50px]">
    <div class="flex w-full h-full">
      <img
          src="@/assets/cabbage.png"
          class="h-20 w-20 fixed left-10 bottom-10 cursor-move"
          @contextmenu="openContextMenu($event)"
          @dblclick="controlAITalkBar"
          @mousedown="startDrag" @mousemove="onDrag" @mouseup="stopDrag" @mouseleave="stopDrag"
      >
    </div>
  </div>
</template>

<script setup>
import {ref, onMounted, onUnmounted} from 'vue';
import {useDragResize} from '@/components/ui/DragTitleBar.js';
import { useErrorHandler } from '@/composables/useErrorHandler.js';
import { appService } from '@/utils/bridge.js';

const { error: logError } = useErrorHandler('Pet');
const {dragState, startDrag, stopDrag, onDrag, stopResize, onResize} = useDragResize();

const showContextMenu = ref(false);
const contextMenuX = ref(0);
const contextMenuY = ref(0);
let isClosingMenu = false;

const openContextMenu = (e) => {
  e.preventDefault();
  if (showContextMenu.value) {
    if (!isClosingMenu) {
      isClosingMenu = true;
      closeContextMenu();
      // 在一定时间后重置标记，避免影响后续操作
      setTimeout(() => {
        isClosingMenu = false;
      }, 100);
    }
  } else {
    if (!isClosingMenu) {
      showContextMenu.value = true;
      contextMenuX.value = e.clientX;
      contextMenuY.value = e.clientY;
      const closeOnRightClick = (event) => {
        if (event.button === 2) {
          isClosingMenu = true;
          closeContextMenu();
          document.removeEventListener('mousedown', closeOnRightClick);
          // 在一定时间后重置标记，避免影响后续操作
          setTimeout(() => {
            isClosingMenu = false;
          }, 100);
        }
      };
      document.addEventListener('mousedown', closeOnRightClick);
    }
  }
};

// 关闭快捷栏
const closeContextMenu = () => {
  showContextMenu.value = false;
};

// 打开AI对话栏
const controlAITalkBar = async () => {
  try {
    await appService.addDockWidget("AITalkBar", "/AITalkBar", "left", "None", JSON.stringify({width: 400, height: 300}));
  } catch (e) {
    logError('Failed to open AITalkBar', e);
  }
};

onMounted(() => {
});

onUnmounted(() => {
});
</script>
<template>
  <div class="relative min-w-[300px] min-h-screen border-2 border-[#84a65b] bg-black/70">
    <!-- 标题栏 -->
    <div class="titlebar flex items-center w-full cursor-move select-none justify-between rounded-t-md bg-black p-2">
      <div class="w-auto whitespace-nowrap font-medium text-white">设置</div>
      <!-- 关闭按钮 -->
      <button @click.stop="CloseDock"
              class="rounded px-2 py-1 text-sm text-white transition-colors duration-200 hover:bg-gray-600 bg-gray-700">
        ×
      </button>
    </div>

    <!-- 按钮容器 -->
    <div class="button-group flex flex-col items-center space-y-4 p-4">
      <button
          @click.stop="Archive"
          class="w-full max-w-xs rounded-md bg-[#5f9dc6]/50 px-6 py-3 font-bold text-black/80 hover:bg-[#5f9dc6]/70">
        <p class="text-center text-sm sm:text-base md:text-lg">存档</p>
      </button>
      <button
          @click="GoWelcome"
          class="w-full max-w-xs rounded-md bg-[#5f9dc6]/50 px-6 py-3 font-bold text-black/80 hover:bg-[#5f9dc6]/70">
        <p class="text-center text-sm sm:text-base md:text-lg">返回初始页面</p>
      </button>
      <button
          @click.stop="Out"
          class="w-full max-w-xs rounded-md bg-[#5f9dc6]/50 px-6 py-3 font-bold text-black/80 hover:bg-[#5f9dc6]/70">
        <p class="text-center text-sm sm:text-base md:text-lg">退出引擎</p>
      </button>
    </div>
  </div>
</template>

<script setup>
import {ref, onMounted, onUnmounted} from 'vue';
import {useDragResize} from '@/components/ui/DragTitleBar.js';
import {useRouter} from 'vue-router';
import { appService, projectService } from '@/utils/bridge.js';
import { useErrorHandler } from '@/composables/useErrorHandler.js';

const { error: logError } = useErrorHandler('SetUp');
const router = useRouter();
const {stopDrag, onDrag} = useDragResize();
const showContextMenu = ref(false);
const sceneImages = ref([]);
const showArchiveDialog = ref(false);
const archiveName = ref('');

const CloseDock = async () => {
  try {
    await appService.removeDockWidget("SetUp");
  } catch (e) {
    logError("Failed to close SetUp dock", e);
  }
};

const Archive = async () => {
  if (projectService.sceneSave) {
    const SceneData = {
      actors: sceneImages.value.map(scene => ({
        name: scene.name,
        path: scene.path,
        type: scene.type
      }))
    };
    try {
      await projectService.sceneSave(JSON.stringify(SceneData));
    } catch (e) {
      logError("Failed to save scene", e);
    }
  }

  try {
    const NewArchive = {
      id: Date.now(),
      name: '未命名存档',
      time: new Date().toLocaleDateString('zh-CN', {
        year: 'numeric',
        month: '2-digit',
        day: '2-digit'
      }),
      sceneData: sceneImages.value.map(scene => ({
        name: scene.name,
        path: scene.path,
        type: scene.type
      }))
    };
    // 存储到 localStorage
    const existingSaves = JSON.parse(localStorage.getItem('archives') || '[]');
    existingSaves.unshift(NewArchive);
    localStorage.setItem('archives', JSON.stringify(existingSaves));

    await appService.sendCommandToMain("go_home", "");
    await appService.removeDockWidget("Pet");
    await appService.removeDockWidget("AITalkBar");
    await appService.removeDockWidget("Object");
    await appService.removeDockWidget("SceneBar");
    await appService.removeDockWidget("SetUp");
  } catch (error) {
    logError('存档失败', error);
  }
}

const GoWelcome = async () => {
  try {
    await appService.sendCommandToMain("go_home", "");
    await appService.removeDockWidget("Pet");
    await appService.removeDockWidget("AITalkBar");
    await appService.removeDockWidget("Object");
    await appService.removeDockWidget("SceneBar");
    await appService.removeDockWidget("SetUp");
  } catch (e) {
    logError("Failed to go welcome", e);
  }
};

const Out = async () => {
  try {
    await appService.closeProcess();
  } catch (e) {
    logError("Failed to close process", e);
  }
}

onMounted(() => {
  document.addEventListener('mousemove', onDrag);
  document.addEventListener('mouseup', stopDrag);
});

onUnmounted(() => {
  // No signals to disconnect
});
</script>

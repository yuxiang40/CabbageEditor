<template>
  <div class="border-2 border-[#84a65b] min-h-screen relative bg-[#282828]/70">
    <DockTitleBar title="场景" extraClass="bg-[#84A65B] rounded-t-md" @close="CloseFloat"/>
    <!-- 四周拖动边框 -->
    <div class="absolute top-0 left-0 w-full h-2 cursor-n-resize z-40" @mousedown="(e) => startResize(e, 'n')"></div>
    <div class="absolute bottom-0 left-0 w-full h-2 cursor-s-resize z-40" @mousedown="(e) => startResize(e, 's')"></div>
    <div class="absolute top-0 left-0 h-full w-2 cursor-w-resize z-40" @mousedown="(e) => startResize(e, 'w')"></div>
    <div class="absolute top-0 right-0 h-full w-2 cursor-e-resize z-40" @mousedown="(e) => startResize(e, 'e')"></div>
    <div class="absolute top-0 left-0 w-4 h-4 cursor-nw-resize z-40" @mousedown="(e) => startResize(e, 'nw')"></div>
    <div class="absolute top-0 right-0 w-4 h-4 cursor-ne-resize z-40" @mousedown="(e) => startResize(e, 'ne')"></div>
    <div class="absolute bottom-0 left-0 w-4 h-4 cursor-sw-resize z-40" @mousedown="(e) => startResize(e, 'sw')"></div>
    <div class="absolute bottom-0 right-0 w-4 h-4 cursor-se-resize z-40" @mousedown="(e) => startResize(e, 'se')"></div>

    <!-- 主内容区域 -->
    <div class="flex flex-col" style="height: calc(100vh - 48px);">
      <!-- 工具栏 -->
      <div class="flex items-center gap-1 px-2 py-1.5 bg-[#3c3c3c]/60 border-b border-[#1a1a1a]/30">
        <!-- 导入下拉 -->
        <div class="relative">
          <button @click.stop="ToggleModelDropdown"
                  class="p-1.5 hover:bg-[#545454] rounded text-[#e0e0e0] text-xs flex items-center gap-1"
                  title="导入">
            <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 4v16m8-8H4"></path>
            </svg>
            <svg class="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7"></path>
            </svg>
          </button>
          <div v-if="ShowModelDropdown"
               v-click-outside="CloseModelDropdown"
               class="absolute z-20 mt-1 w-32 bg-[#3c3c3c] rounded shadow-lg border border-[#1a1a1a]">
            <button @click.stop="HandleFileImport"
                    class="block w-full px-3 py-1.5 text-xs text-[#e0e0e0] hover:bg-[#545454] text-left">
              📦 模型
            </button>
            <button @click.stop="HandleSceneImport"
                    class="block w-full px-3 py-1.5 text-xs text-[#e0e0e0] hover:bg-[#545454] text-left">
              🎬 场景
            </button>
            <button @click.stop="HandleMultimediaImport"
                    class="block w-full px-3 py-1.5 text-xs text-[#e0e0e0] hover:bg-[#545454] text-left">
              🎵 多媒体
            </button>
          </div>
        </div>
        <button @click.stop="ImportLightSource"
                class="p-1.5 hover:bg-[#545454] rounded text-[#e0e0e0]" title="添加灯光">
          <svg class="w-4 h-4" fill="currentColor" viewBox="0 0 24 24">
            <path d="M12 2a7 7 0 0 1 7 7c0 2.38-1.19 4.47-3 5.74V17a1 1 0 0 1-1 1H9a1 1 0 0 1-1-1v-2.26C6.19 13.47 5 11.38 5 9a7 7 0 0 1 7-7M9 21v-1h6v1a1 1 0 0 1-1 1h-4a1 1 0 0 1-1-1m3-17a5 5 0 0 0-5 5c0 2.05 1.23 3.81 3 4.58V16h4v-2.42c1.77-.77 3-2.53 3-4.58a5 5 0 0 0-5-5z"/>
          </svg>
        </button>
        <button @click.stop="ImportCamera"
                class="p-1.5 hover:bg-[#545454] rounded text-[#e0e0e0]" title="添加摄像头">
          <svg class="w-4 h-4" fill="currentColor" viewBox="0 0 24 24">
            <path d="M17 10.5V7c0-.55-.45-1-1-1H4c-.55 0-1 .45-1 1v10c0 .55.45 1 1 1h12c.55 0 1-.45 1-1v-3.5l4 4v-11l-4 4z"/>
          </svg>
        </button>
        <div class="w-px h-4 bg-[#1a1a1a] mx-1"></div>
        <button @click.stop="SaveScene"
                class="p-1.5 hover:bg-[#545454] rounded text-[#e0e0e0]" title="保存场景">
          <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 7H5a2 2 0 00-2 2v9a2 2 0 002 2h14a2 2 0 002-2V9a2 2 0 00-2-2h-3m-1 4l-3 3m0 0l-3-3m3 3V4"></path>
          </svg>
        </button>
        <button @click.stop="DayNightCycle"
                class="p-1.5 hover:bg-[#545454] rounded text-[#e0e0e0]" title="昼夜循环">
          <svg class="w-4 h-4" fill="currentColor" viewBox="0 0 24 24">
            <path d="M12 3a9 9 0 1 0 9 9c0-.46-.04-.92-.1-1.36a5.389 5.389 0 0 1-4.4 2.26 5.403 5.403 0 0 1-3.14-9.8c-.44-.06-.9-.1-1.36-.1z"/>
          </svg>
        </button>
      </div>

      <!-- 光照控制 -->
      <div class="flex items-center gap-2 px-2 py-1.5 bg-[#353535]/60 border-b border-[#1a1a1a]/30">
        <span class="text-[#909090] text-xs">☀️</span>
        <div class="flex items-center gap-1">
          <span class="text-[#909090] text-xs w-3">X</span>
          <input type="number" step="0.1" @change="UpdateSunPosition" @input="e => px = e.target.value"
                 class="w-14 px-1 py-0.5 text-xs text-center bg-[#1a1a1a] text-[#e0e0e0] rounded border border-[#3c3c3c] focus:border-[#84a65b] focus:outline-none"
                 :value="px"/>
        </div>
        <div class="flex items-center gap-1">
          <span class="text-[#909090] text-xs w-3">Y</span>
          <input type="number" step="0.1" @change="UpdateSunPosition" @input="e => py = e.target.value"
                 class="w-14 px-1 py-0.5 text-xs text-center bg-[#1a1a1a] text-[#e0e0e0] rounded border border-[#3c3c3c] focus:border-[#84a65b] focus:outline-none"
                 :value="py"/>
        </div>
        <div class="flex items-center gap-1">
          <span class="text-[#909090] text-xs w-3">Z</span>
          <input type="number" step="0.1" @change="UpdateSunPosition" @input="e => pz = e.target.value"
                 class="w-14 px-1 py-0.5 text-xs text-center bg-[#1a1a1a] text-[#e0e0e0] rounded border border-[#3c3c3c] focus:border-[#84a65b] focus:outline-none"
                 :value="pz"/>
        </div>
      </div>

      <!-- 场景树 -->
      <div class="flex-1 overflow-y-auto bg-[#282828]/50">
        <!-- 场景根节点 -->
        <div class="select-none">
          <!-- Scene Collection -->
          <div class="flex items-center px-2 py-1 bg-[#3c3c3c]/50 border-b border-[#1a1a1a]/30">
            <svg class="w-3 h-3 text-[#909090] mr-1" fill="currentColor" viewBox="0 0 24 24">
              <path d="M7 10l5 5 5-5z"/>
            </svg>
            <span class="text-xs text-[#e0e0e0] font-medium">Scene Collection</span>
            <span class="ml-auto text-xs text-[#666]">{{ sceneImages.length }}</span>
          </div>
          
          <!-- 对象列表 -->
          <div class="pl-2">
            <div v-for="(scene, index) in sceneImages" 
                 :key="scene.name" 
                 class="group flex items-center px-2 py-0.5 hover:bg-[#3c3c3c]/50 cursor-pointer border-l-2 border-transparent hover:border-[#84a65b]"
                 :class="{ 'bg-[#264f78]/60': selectedItem === scene.name }"
                 @click="selectedItem = scene.name"
                 @dblclick="ControlObject(scene)">
              <!-- 图标 -->
              <span class="w-5 flex-shrink-0">
                <template v-if="scene.type === 'light'">
                  <svg class="w-4 h-4 text-[#ffd54f]" fill="currentColor" viewBox="0 0 24 24">
                    <path d="M12 2a7 7 0 0 1 7 7c0 2.38-1.19 4.47-3 5.74V17a1 1 0 0 1-1 1H9a1 1 0 0 1-1-1v-2.26C6.19 13.47 5 11.38 5 9a7 7 0 0 1 7-7z"/>
                  </svg>
                </template>
                <template v-else-if="scene.type === 'camera'">
                  <svg class="w-4 h-4 text-[#90caf9]" fill="currentColor" viewBox="0 0 24 24">
                    <path d="M17 10.5V7c0-.55-.45-1-1-1H4c-.55 0-1 .45-1 1v10c0 .55.45 1 1 1h12c.55 0 1-.45 1-1v-3.5l4 4v-11l-4 4z"/>
                  </svg>
                </template>
                <template v-else>
                  <svg class="w-4 h-4 text-[#e0e0e0]" fill="currentColor" viewBox="0 0 24 24">
                    <path d="M12 2L2 7l10 5 10-5-10-5zM2 17l10 5 10-5M2 12l10 5 10-5"/>
                  </svg>
                </template>
              </span>
              <!-- 名称 -->
              <span class="text-xs text-[#e0e0e0] truncate flex-1" :title="scene.name">
                {{ scene.name }}
              </span>
              <!-- 类型标签 -->
              <span class="text-[10px] text-[#666] mr-2 hidden group-hover:inline">
                {{ getTypeShort(scene.type) }}
              </span>
              <!-- 删除按钮 -->
              <button @click.stop="DeleteActor(scene)"
                      class="w-5 h-5 flex items-center justify-center text-[#666] hover:text-red-400 hover:bg-red-400/20 rounded transition-all"
                      title="删除">
                <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16"/>
                </svg>
              </button>
            </div>
            
            <!-- 空状态 -->
            <div v-if="sceneImages.length === 0" class="px-4 py-8 text-center">
              <span class="text-xs text-[#666]">场景为空，点击 + 添加对象</span>
            </div>
          </div>
        </div>
      </div>

      <!-- 底部状态栏 -->
      <div class="flex items-center justify-between px-2 py-1 bg-[#3c3c3c]/60 border-t border-[#1a1a1a]/30 text-[10px] text-[#909090]">
        <span>对象: {{ sceneImages.length }}</span>
        <span>{{ currentSceneName }}</span>
      </div>
    </div>
  </div>
</template>

<script setup>
import {ref, onMounted, onUnmounted} from 'vue';
import {useRoute} from 'vue-router';
import {useDragResize} from '@/components/ui/DragTitleBar.js';
import DockTitleBar from '@/components/ui/DockTitleBar.vue';
import { appService, sceneService, projectService } from '@/utils/bridge.js';
import { DEFAULT_SCENE_NAME } from '@/utils/constants.js';
import { useErrorHandler } from '@/composables/useErrorHandler.js';

const { error: logError, warn: logWarn } = useErrorHandler('SceneBar');

const getTypeShort = (type) => {
  const lowerType = (type || 'obj').toLowerCase();
  const typeMap = {
    'light': 'Light',
    'camera': 'Camera',
    'obj': 'Mesh',
    'fbx': 'Mesh',
    '3ds': 'Mesh',
    'dae': 'Mesh',
    'usd': 'Mesh',
    'usdz': 'Mesh',
    'usda': 'Mesh',
    'mp4': 'Video',
    'avi': 'Video',
    'mov': 'Video',
    'mp3': 'Audio',
    'wav': 'Audio'
  };
  return typeMap[lowerType] || 'Object';
};

const selectedItem = ref(null);

const {
  resizeState,
  startResize,
  stopDrag,
  onDrag,
  stopResize,
  onResize
} = useDragResize();

const sceneImages = ref([]);
const route = useRoute();
const currentSceneName = ref('');
const px = ref('1.0'), py = ref('1.0'), pz = ref('1.0');
const recording = ref(false);

const ControlObject = async (scene) => {
  const widgetName = `Object_${scene.name}`;
  const routePath = `/Object?sceneName=${currentSceneName.value}&objectName=${scene.name}&path=${encodeURIComponent(scene.path)}&routename=${widgetName}`;
  try {
    await appService.addDockWidget(widgetName, routePath, "right", "None", JSON.stringify({
      width: 520,
      height: 640
    }));
  } catch (e) {
    logError("Failed to open Object dock", e);
  }
};

const UpdateSunPosition = async () => {
  const payload = JSON.stringify({
    sceneName: currentSceneName.value,
    px: parseFloat(px.value),
    py: parseFloat(py.value),
    pz: parseFloat(pz.value)
  });
  try {
    await sceneService.sunDirection(payload);
  } catch (e) {
    logError("Failed to update sun position", e);
  }
};

const SaveScene = async () => {
  const sceneData = {
    actors: sceneImages.value.map(scene => ({name: scene.name, path: scene.path, type: scene.type}))
  };
  try {
    await projectService.sceneSave(JSON.stringify(sceneData));
  } catch (e) {
    logError("Failed to save scene", e);
  }
};

const ShowModelDropdown = ref(false);
const ToggleModelDropdown = () => {
  ShowModelDropdown.value = !ShowModelDropdown.value;
};
const CloseModelDropdown = () => {
  ShowModelDropdown.value = false;
};

// 生成唯一名称（避免重复）
const generateUniqueName = (baseName) => {
  let name = baseName;
  let counter = 1;
  while (sceneImages.value.find(item => item.name === name)) {
    name = `${baseName}_${counter}`;
    counter++;
  }
  return name;
};

// 灯光资源路径
const LIGHT_MODEL_PATH = 'assets/Ball.obj';
// 摄像头资源路径
const CAMERA_MODEL_PATH = 'assets/Ball.obj';

const ImportLightSource = () => {
  ShowModelDropdown.value = false;
  const lightName = generateUniqueName('Light');
  addActorToList({
    name: lightName,
    path: LIGHT_MODEL_PATH,
    type: 'light'
  });
};

const ImportCamera = () => {
  ShowModelDropdown.value = false;
  const cameraName = generateUniqueName('Camera');
  addActorToList({
    name: cameraName,
    path: CAMERA_MODEL_PATH,
    type: 'camera'
  });
};

/**
 * 添加 Actor 到列表（避免重复）
 */
const addActorToList = (actor) => {
  if (!actor || !actor.name) return;
  if (!sceneImages.value.find(item => item.name === actor.name)) {
    sceneImages.value.push({
      name: actor.name,
      path: actor.path,
      type: actor.type || 'obj'
    });
  }
};

const HandleFileImport = async () => {
  ShowModelDropdown.value = false;
  try {
    const result = await projectService.openFileDialog(currentSceneName.value, 'model');
    if (result.status === 'success' && result.actor) {
      addActorToList(result.actor);
    }
  } catch (e) {
    logError("File import failed", e);
  }
};

const HandleMultimediaImport = async () => {
  ShowModelDropdown.value = false;
  try {
    const result = await projectService.openFileDialog(currentSceneName.value, 'multimedia');
    if (result.status === 'success' && result.actor) {
      addActorToList(result.actor);
    }
  } catch (e) {
    logError("Multimedia import failed", e);
  }
};

const HandleSceneImport = async () => {
  ShowModelDropdown.value = false;
  try {
    const result = await projectService.openFileDialog(currentSceneName.value, 'scene');
    if (result.status === 'success' && Array.isArray(result.actors)) {
      sceneImages.value = result.actors.map(actor => ({
        name: actor.name || actor.path.split('/').pop().split('.')[0],
        path: actor.path,
        type: actor.type || 'obj'
      }));
    }
  } catch (e) {
    logError("Scene import failed", e);
  }
};

const ToggleRecord = () => {
  recording.value = !recording.value;
  logWarn('录制功能未实现');
};

// 切换选中状态
const toggleVisibility = (scene) => {
  scene.visible = scene.visible !== false ? false : true;
};

const DeleteActor = async (scene) => {
  // 先从前端列表删除
  sceneImages.value = sceneImages.value.filter(item => item.name !== scene.name);
  
  // 关闭对应的 Object Dock
  try {
    await appService.removeDockWidget(`Object_${scene.name}`);
  } catch {
    // 忽略（可能 Dock 不存在）
  }
  
  // 尝试从后端删除（灯光/摄像头等纯前端添加的会失败，忽略即可）
  try {
    await sceneService.removeActor(currentSceneName.value, scene.name);
  } catch {
    // 忽略后端错误
  }
};

let dayNightInterval = null;
const DayNightCycle = () => {
  if (dayNightInterval) {
    clearInterval(dayNightInterval);
    dayNightInterval = null;
    return;
  }
  
  let currentTime = 0;
  dayNightInterval = setInterval(() => {
    currentTime = (currentTime + 1) % 1440;
    const x = Math.cos(currentTime * Math.PI * 2 / 1440);
    const y = Math.sin(currentTime * Math.PI * 2 / 1440);
    const z = 0.0;

    px.value = x.toFixed(2);
    py.value = y.toFixed(2);
    pz.value = z.toFixed(2);

    sceneService.sunDirection(JSON.stringify({
      sceneName: currentSceneName.value,
      px: x, py: y, pz: z
    })).catch(() => {});
  }, 100);
};

const CloseFloat = async () => {
  try {
    await appService.removeDockWidget("SceneBar");
  } catch (e) {
    logError("Failed to close dock", e);
  }
};

onMounted(() => {
  currentSceneName.value = route.query.sceneName || DEFAULT_SCENE_NAME;
});

onUnmounted(() => {
  if (dayNightInterval) {
    clearInterval(dayNightInterval);
    dayNightInterval = null;
  }
});
</script>
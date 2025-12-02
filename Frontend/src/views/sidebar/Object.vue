<template>
  <div class=" border-2 border-[#84a65b] min-h-screen relative">
    <DockTitleBar title="模型属性" extraClass="bg-[#84A65B] rounded-t-md" @close="CloseFloat"/>
    <!-- 四周拖动边框 -->
    <div class="absolute top-0 left-0 w-full h-2 cursor-n-resize z-40" @mousedown="(e) => startResize(e, 'n')"></div>
    <div class="absolute bottom-0 left-0 w-full h-2 cursor-s-resize z-40" @mousedown="(e) => startResize(e, 's')"></div>
    <div class="absolute top-0 left-0 h-full w-2 cursor-w-resize z-40" @mousedown="(e) => startResize(e, 'w')"></div>
    <div class="absolute top-0 right-0 h-full w-2 cursor-e-resize z-40" @mousedown="(e) => startResize(e, 'e')"></div>
    <div class="absolute top-0 left-0 w-4 h-4 cursor-nw-resize z-40" @mousedown="(e) => startResize(e, 'nw')"></div>
    <div class="absolute top-0 right-0 w-4 h-4 cursor-ne-resize z-40" @mousedown="(e) => startResize(e, 'ne')"></div>
    <div class="absolute bottom-0 left-0 w-4 h-4 cursor-sw-resize z-40" @mousedown="(e) => startResize(e, 'sw')"></div>
    <div class="absolute bottom-0 right-0 w-4 h-4 cursor-se-resize z-40" @mousedown="(e) => startResize(e, 'se')"></div>

    <div class="p-4 shadow-md w-full bg-[#a8a4a3]/65 flex flex-col" style="height: calc(100vh - 48px);">
      <div class="p-2 border-b border-gray-400">
        <div class="flex items-center space-x-2">
          <label class="text-gray-600">角色</label>
          <input type="text" placeholder="角色路径"
                 class="flex-1 p-2 border rounded-md focus:outline-none focus:ring-2 focus:ring-blue-400"
                 v-model="character"/>
        </div>
      </div>

      <!-- 标签页切换 -->
      <div class="flex border-b border-gray-400 bg-[#686868]/70">
        <button
            @click="ActiveTab = 'Params'"
            :class="[ActiveTab === 'Params' ? 'bg-gray-700 text-white' : 'bg-[#a8a4a3]/80 hover:bg-gray-600 text-black']"
            class="flex-1 px-4 py-2 text-sm hover:bg-[#a8a4a3]/80 transition-colors duration-200">
          调整
        </button>
        <button
            @click="ActiveTab = 'Material'"
            :class="[ActiveTab === 'Material' ? 'bg-gray-700 text-white' : 'bg-[#a8a4a3]/80 hover:bg-gray-600 text-black']"
            class="flex-1 px-4 py-2 text-sm hover:bg-[#a8a4a3]/80 transition-colors duration-200">
          材质
        </button>
        <button
            @click="ActiveTab = 'BlocklyProgram'"
            :class="[ActiveTab === 'BlocklyProgram' ? 'bg-gray-700 text-white' : 'bg-[#a8a4a3]/80 hover:bg-gray-600 text-black']"
            class="flex-1 px-4 py-2 text-sm hover:bg-[#a8a4a3]/80 transition-colors duration-200">
          Blockly编程
        </button>
      </div>

      <div class="flex-1 overflow-auto">
        <!-- Blockly编程 Tab -->
        <div v-show="ActiveTab === 'BlocklyProgram'" class="h-full flex flex-col">
          <div id="blockdiv" class="blockly-container flex-1"></div>
        </div>

        <!-- 材质Tab -->
        <div v-show="ActiveTab === 'Material'" class="p-4 text-white">
          <!-- 功能补充 -->
        </div>

        <div v-show="ActiveTab === 'Params'" class="p-4 space-y-4">
          <!-- 坐标部分 -->
          <div class="flex items-center justify-between space-x-4 mb-4 bg-gray-800/50 p-3 rounded-lg border-l-4 border-green-600">
            <label class="text-white font-medium whitespace-nowrap">坐标：</label>
            <label class="text-red-400 font-bold">x</label>
            <input type="number" step="0.1" @change="UpdatePosition" @input="e => px = e.target.value"
                  class="w-20 p-2 text-center border rounded-md focus:outline-none focus:ring-2 focus:ring-blue-400 bg-gray-700 text-white"
                  :value="px"/>
            <label class="text-blue-400 font-bold">y</label>
            <input type="number" step="0.1" @change="UpdatePosition" @input="e => py = e.target.value"
                  class="w-20 p-2 text-center border rounded-md focus:outline-none focus:ring-2 focus:ring-blue-400 bg-gray-700 text-white"
                  :value="py"/>
            <label class="text-green-400 font-bold">z</label>
            <input type="number" step="0.1" @change="UpdatePosition" @input="e => pz = e.target.value"
                  class="w-20 p-2 text-center border rounded-md focus:outline-none focus:ring-2 focus:ring-blue-400 bg-gray-700 text-white"
                  :value="pz"/>
          </div>

          <!-- 旋转部分 -->
          <div class="flex items-center justify-between space-x-4 mb-4 bg-gray-800/50 p-3 rounded-lg border-l-4 border-blue-600">
            <label class="text-white font-medium whitespace-nowrap">旋转：</label>
            <label class="text-red-400 font-bold">x</label>
            <input type="number" step="0.1" @change="UpdateRotation" @input="e => rx = e.target.value"
                  class="w-20 p-2 text-center border rounded-md focus:outline-none focus:ring-2 focus:ring-blue-400 bg-gray-700 text-white"
                  :value="rx"/>
            <label class="text-blue-400 font-bold">y</label>
            <input type="number" step="0.1" @change="UpdateRotation" @input="e => ry = e.target.value"
                  class="w-20 p-2 text-center border rounded-md focus:outline-none focus:ring-2 focus:ring-blue-400 bg-gray-700 text-white"
                  :value="ry"/>
            <label class="text-green-400 font-bold">z</label>
            <input type="number" step="0.1" @change="UpdateRotation" @input="e => rz = e.target.value"
                  class="w-20 p-2 text-center border rounded-md focus:outline-none focus:ring-2 focus:ring-blue-400 bg-gray-700 text-white"
                  :value="rz"/>
          </div>

          <!-- 缩放部分 -->
          <div class="flex items-center justify-between space-x-4 mb-4 bg-gray-800/50 p-3 rounded-lg border-l-4 border-purple-600">
            <label class="text-white font-medium whitespace-nowrap">缩放：</label>
            <label class="text-red-400 font-bold">x</label>
            <input type="number" step="0.1" @change="UpdateScale" @input="e => sx = e.target.value"
                  class="w-20 p-2 text-center border rounded-md focus:outline-none focus:ring-2 focus:ring-blue-400 bg-gray-700 text-white"
                  :value="sx"/>
            <label class="text-blue-400 font-bold">y</label>
            <input type="number" step="0.1" @change="UpdateScale" @input="e => sy = e.target.value"
                  class="w-20 p-2 text-center border rounded-md focus:outline-none focus:ring-2 focus:ring-blue-400 bg-gray-700 text-white"
                  :value="sy"/>
            <label class="text-green-400 font-bold">z</label>
            <input type="number" step="0.1" @change="UpdateScale" @input="e => sz = e.target.value"
                  class="w-20 p-2 text-center border rounded-md focus:outline-none focus:ring-2 focus:ring-blue-400 bg-gray-700 text-white"
                  :value="sz"/>
          </div>
        </div>

      </div>
    </div>
  </div>
  <div class="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50" v-if="showExportModal">
    <div class="bg-white rounded-lg p-6 w-[70%] max-w-2xl mx-auto">
      <div class="flex justify-between items-center mb-4">
        <h3 class="text-lg font-semibold">导出代码</h3>
        <button @click="showExportModal = false" class="text-gray-500 hover:text-gray-700">
          ×
        </button>
      </div>
      <pre class="bg-gray-100 p-4 rounded-md overflow-auto max-h-96">{{ exportedCode }}</pre>
      <div class="mt-4 flex justify-end space-x-2">
        <button
            @click="CopyToClipboard"
            class="px-4 py-2 bg-blue-600 text-white rounded hover:bg-blue-500 transition-colors"
        >
          复制代码
        </button>
        <button
            @click="showExportModal = false"
            class="px-4 py-2 bg-gray-500 text-white rounded hover:bg-gray-600 transition-colors"
        >
          关闭
        </button>
      </div>
    </div>
  </div>
</template>

<script setup>
import {ref, onMounted, onUnmounted, watch, nextTick} from 'vue';
import {useRoute} from 'vue-router';
import * as Blockly from 'blockly/core';
import * as CN from 'blockly/msg/zh-hans';
import {pythonGenerator} from 'blockly/python';
import {useDragResize} from '@/components/ui/DragTitleBar.js';
import DockTitleBar from '@/components/ui/DockTitleBar.vue'
import { appService, sceneService, scriptingService } from '@/utils/bridge.js';
import { useErrorHandler } from '@/composables/useErrorHandler.js';

const { error: logError, warn: logWarn } = useErrorHandler('Object');
const {dragState, startDrag, startResize, stopDrag, onDrag, stopResize, onResize} = useDragResize();
const workspace = ref(null);
const workspaceChangeListener = ref(null);  // 保存监听器引用以便清理
const undoCleanupTimer = ref(null);  // 定期清理 undo 栈的定时器
const character = ref('');
const px = ref('0.0'), py = ref('0.0'), pz = ref('0.0');
const rx = ref('0.0'), ry = ref('0.0'), rz = ref('0.0');
const sx = ref('1.0'), sy = ref('1.0'), sz = ref('1.0');
const ActiveTab = ref('Params');

const route = useRoute();
const scenename = ref(null);
const actorname = ref(null);
const routename = ref(null);
const flash = ref(null);
const showExportModal = ref(false);
const exportedCode = ref('');

import {defineEngineBlocks} from '@/blockly/blocks/engine.js';
import {defineAppearanceBlocks} from '@/blockly/blocks/appearance.js';
import {defineEventBlocks} from '@/blockly/blocks/event.js';
import {defineControlBlocks} from '@/blockly/blocks/control.js';
import {defineDetectBlocks} from '@/blockly/blocks/detect.js';
import {defineMathBlocks} from '@/blockly/blocks/math.js';
import {defineVariableBlocks} from '@/blockly/blocks/variable.js';
import {defineListBlocks} from '@/blockly/blocks/list.js';

import {defineEngineGenerators} from '@/blockly/generators/engine.js';
import {defineAppearanceGenerators} from '@/blockly/generators/appearance.js';
import {defineEventGenerators} from '@/blockly/generators/event.js';
import {defineControlGenerators} from '@/blockly/generators/control.js';
import {defineDetectGenerators} from '@/blockly/generators/detect.js';
import {defineMathGenerators} from '@/blockly/generators/math.js';
import {defineVariableGenerators} from '@/blockly/generators/variable.js';
import {defineListGenerators} from '@/blockly/generators/list.js';

import {BLOCK_CATEGORY_MAP} from '@/blockly/configs/categoryMap.js';
import {WORKSPACE_CONFIG} from '@/blockly/configs/workspaceConfig.js';
import '@/blockly/configs/renderer.js'

const broadcastList = ref([]);
const createNewBroadcast = () => {
  const newBroadcastName = prompt('请输入新广播的名称：');
  if (newBroadcastName && newBroadcastName.trim() !== '') {
    broadcastList.value.push(newBroadcastName.trim());
  }
};

// 使用模块级变量存储当前 actorname，供 block 定义使用
// 这样 block 定义只需注册一次，但可以动态获取当前 actor
let currentActorName = '';
let blocksRegistered = false;

// 提供给 block 定义使用的 getter
const getActorName = () => currentActorName;

const initBlocklyAndGenerators = () => {
  // 更新当前 actor 名称
  currentActorName = actorname.value || '';
  
  // blocks 和 generators 只需全局注册一次
  if (!blocksRegistered) {
    // 传入 getter 函数而非 ref，避免闭包问题
    defineEngineBlocks({ get value() { return currentActorName; } });
    defineAppearanceBlocks({ get value() { return currentActorName; } });
    defineEventBlocks({ get value() { return currentActorName; } }, flash, broadcastList, createNewBroadcast);
    defineControlBlocks({ get value() { return currentActorName; } });
    defineDetectBlocks({ get value() { return currentActorName; } });
    defineMathBlocks();
    defineVariableBlocks();
    defineListBlocks({ get value() { return currentActorName; } });

    defineEngineGenerators();
    defineAppearanceGenerators();
    defineEventGenerators();
    defineControlGenerators();
    defineDetectGenerators();
    defineMathGenerators();
    defineVariableGenerators();
    defineListGenerators();
    
    blocksRegistered = true;
  }
};

const saveWorkspaceToFile = async (workspaceData) => {
  try {
    if (!window.showSaveFilePicker) {
      logError('File System Access API不可用');
      return false;
    }

    const jsonStr = JSON.stringify(workspaceData, null, 2);
    const options = {
      types: [{
        description: 'JSON文件',
        accept: {
          'application/json': ['.json']
        }
      }],
      suggestedName: `blockly_workspace_${Date.now()}.json`
    };

    const handle = await window.showSaveFilePicker(options);
    const writable = await handle.createWritable();

    await writable.write(jsonStr);
    await writable.close();

    return true;
  } catch (e) {
    logError('保存文件失败', e);
    return false;
  }
};

const loadWorkspaceFromFile = async () => {
  try {
    if (!window.showOpenFilePicker) {
      logError('File System Access API不可用');
      return false;
    }

    const [fileHandle] = await window.showOpenFilePicker({
      types: [{
        description: 'JSON文件',
        accept: {
          'application/json': ['.json']
        }
      }]
    });

    const file = await fileHandle.getFile();
    const content = await file.text();

    if (!content || content.trim() === '') {
      logError('文件内容为空');
      return false;
    }

    const workspaceData = JSON.parse(content);

    if (!workspaceData ||
        typeof workspaceData !== 'object' ||
        !workspaceData.blocks ||
        typeof workspaceData.blocks !== 'object') {
      logError('无效的工作区数据格式');
      return false;
    }

    workspace.value.clear();

    Blockly.serialization.workspaces.load(workspaceData, workspace.value);
    // 工作区已从文件载入
    return true;
  } catch (e) {
    if (e.name !== 'AbortError') {
      logError('载入工作区失败', e);
    }
    return false;
  }
};


const initBlockly = () => {
  try {
    const blocklyDiv = document.getElementById('blockdiv');
    if (!blocklyDiv) {
      logError('Blockly 容器未找到');
      return;
    }

    Blockly.setLocale(CN);
    initBlocklyAndGenerators();

    workspace.value = Blockly.inject(blocklyDiv, WORKSPACE_CONFIG);
    
    // 注册右键菜单（先尝试移除旧的，避免重复注册）
    try { Blockly.ContextMenuRegistry.registry.unregister('saveWorkspace'); } catch {}
    try { Blockly.ContextMenuRegistry.registry.unregister('loadWorkspace'); } catch {}
    try { Blockly.ContextMenuRegistry.registry.unregister('executePythonCode'); } catch {}
    
    Blockly.ContextMenuRegistry.registry.register({
      displayText: '保存工作区',
      preconditionFn: (scope) => {
        return workspace.value && workspace.value.getAllBlocks(false).length > 0 ? 'enabled' : 'disabled';
      },
      callback: async () => {
        const workspaceData = Blockly.serialization.workspaces.save(workspace.value);
        const success = await saveWorkspaceToFile(workspaceData);
        // 保存完成，success 标识是否成功
      },
      scopeType: Blockly.ContextMenuRegistry.ScopeType.WORKSPACE,
      id: 'saveWorkspace',
      weight: 1
    });
    Blockly.ContextMenuRegistry.registry.register({
      displayText: '加载工作区',
      preconditionFn: () => 'enabled',
      callback: async () => {
        await loadWorkspaceFromFile();
      },
      scopeType: Blockly.ContextMenuRegistry.ScopeType.WORKSPACE,
      id: 'loadWorkspace',
      weight: 2
    });
    Blockly.ContextMenuRegistry.registry.register({
      displayText: '运行',
      preconditionFn: (scope) => {
        return workspace.value && workspace.value.getAllBlocks(false).length > 0 ? 'enabled' : 'disabled';
      },
      callback: async () => {
        const code = pythonGenerator.workspaceToCode(workspace.value);
        try {
          await scriptingService.executePythonCode(code, 0);
        } catch (e) {
          logError('脚本执行失败', e);
        }
      },
      scopeType: Blockly.ContextMenuRegistry.ScopeType.WORKSPACE,
      id: 'executePythonCode',
      weight: 3
    });

    const toolbox = blocklyDiv.querySelector('.blocklyToolboxDiv');
    if (toolbox) {
      toolbox.style.overflow = 'hidden';
    }
    const toolboxDiv = document.querySelector('.blocklyToolboxDiv');
    if (toolboxDiv) {
      toolboxDiv.style.overflow = 'hidden';
    }

    // 只添加一次 changeListener，保存引用以便清理
    workspaceChangeListener.value = (event) => {
      try {
        if (event.type === Blockly.Events.BLOCK_CREATE) {
          handleBlockCreate(event);
        }
      } catch (err) {
        logError('Blockly 事件监听异常', err);
      }
    };
    workspace.value.addChangeListener(workspaceChangeListener.value);
  } catch (err) {
    logError('initBlockly 初始化异常', err);
  }
};

// 清理 Blockly undo 栈，释放内存
const clearUndoStack = () => {
  try {
    if (workspace.value) {
      workspace.value.clearUndo();
    }
  } catch (e) {
    // ignore
  }
};

// 清理 Blockly workspace
const disposeBlockly = () => {
  try {
    // 停止清理定时器
    if (undoCleanupTimer.value) {
      clearInterval(undoCleanupTimer.value);
      undoCleanupTimer.value = null;
    }
    
    if (workspace.value) {
      // 移除 changeListener
      if (workspaceChangeListener.value) {
        workspace.value.removeChangeListener(workspaceChangeListener.value);
        workspaceChangeListener.value = null;
      }
      // 清理 undo 栈
      workspace.value.clearUndo();
      // 销毁 workspace（释放所有 DOM、事件、SVG）
      workspace.value.dispose();
      workspace.value = null;
    }
  } catch (e) {
    logError('disposeBlockly 失败', e);
  }
};

const handleBlockCreate = (event) => {
  if (!workspace.value) {
    logWarn('handleBlockCreate: workspace 未初始化');
    return;
  }
  const block = workspace.value.getBlockById(event.blockId);
  if (!block) return;
  const blockType = block.type;
  const categoryName = BLOCK_CATEGORY_MAP[blockType];
  if (categoryName) {
    const toolbox = workspace.value.getToolbox();
    if (toolbox) {
      const categories = toolbox.getToolboxItems();
      const targetCategory = categories.find(cat => cat.name === categoryName);
      if (targetCategory) {
        toolbox.setSelectedItem(targetCategory);
      }
    }
  }
};

const UpdatePosition = async () => {
  try {
    await sceneService.actorOperation(JSON.stringify({
      Operation: "Move",
      sceneName: scenename.value,
      x: parseFloat(px.value),
      y: parseFloat(py.value),
      z: parseFloat(pz.value),
      actorName: actorname.value
    }));
  } catch (e) {
    logError('更新位置失败', e);
  }
}

const UpdateRotation = async () => {
  try {
    await sceneService.actorOperation(JSON.stringify({
      Operation: "Rotate",
      sceneName: scenename.value,
      x: parseFloat(rx.value),
      y: parseFloat(ry.value),
      z: parseFloat(rz.value),
      actorName: actorname.value
    }));
  } catch (e) {
    logError('更新旋转失败', e);
  }
}

const UpdateScale = async () => {
  try {
    await sceneService.actorOperation(JSON.stringify({
      Operation: "Scale",
      sceneName: scenename.value,
      x: parseFloat(sx.value),
      y: parseFloat(sy.value),
      z: parseFloat(sz.value),
      actorName: actorname.value
    }));
  } catch (e) {
    logError('更新缩放失败', e);
  }
}

const CloseFloat = async () => {
  try {
    await appService.removeDockWidget(routename.value);
  } catch (e) {
    logError('关闭 Dock 失败', e);
  }
};

const resizeBlockly = () => {
  try {
    if (!workspace.value) return;
    const div = document.getElementById('blockdiv');
    if (!div) return;
    const parent = div.parentElement;
    if (parent) {
      // 让容器填满父级空间
      div.style.width = parent.clientWidth + 'px';
      div.style.height = parent.clientHeight + 'px';
    }
    if (typeof Blockly !== 'undefined' && workspace.value) {
      Blockly.svgResize(workspace.value);
    }
  } catch (e) {
    logError('resizeBlockly 失败', e);
  }
};

watch(ActiveTab, (val) => {
  if (val === 'BlocklyProgram') {
    nextTick(() => resizeBlockly());
  }
});

const handleWindowResize = () => {
  if (ActiveTab.value === 'BlocklyProgram') resizeBlockly();
};

onMounted(() => {
  try {
    scenename.value = route.query.sceneName || '';
    actorname.value = route.query.objectName || '';
    // 更新模块级变量，供 block 定义使用
    currentActorName = actorname.value;
    character.value = decodeURIComponent(route.query.path || '');
    routename.value = route.query.routename || '';
    initBlockly();
    window.addEventListener('resize', handleWindowResize);
    
    // 每 60 秒清理一次 undo 栈，防止内存无限增长
    undoCleanupTimer.value = setInterval(clearUndoStack, 60000);
    
    if (ActiveTab.value === 'BlocklyProgram') {
      nextTick(() => resizeBlockly());
    }
  } catch (err) {
    logError('mounted 初始化异常', err);
  }
});

onUnmounted(() => {
  window.removeEventListener('resize', handleWindowResize);
  // 销毁 Blockly workspace 防止内存泄漏
  disposeBlockly();
});
</script>

<style scoped>
.blockly-container {
  width: 100%;
  height: 100%;
  min-height: 400px; /* 防止高度塌陷 */
  position: relative;
  overflow: hidden; /* 避免内部滚动条影响渲染尺寸计算 */
}

/* 让 blockly 内部 svg 适配容器 */
.blockly-container :deep(.blocklyWorkspace) {
  width: 100% !important;
  height: 100% !important;
}

#blockdiv :deep(.blocklyZoom) {
  display: flex !important;
  opacity: 1 !important;
}

#blockdiv :deep(.blocklyTrash) {
  opacity: 1 !important;
}

svg {
  display: inline !important;
}

svg[display="none"] {
  display: none !important;
}
</style>
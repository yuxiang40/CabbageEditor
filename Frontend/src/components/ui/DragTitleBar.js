import {ref, onUnmounted} from 'vue';

// 共享的节流函数
const THROTTLE_MS = 1000 / 60; // ~16ms

function createThrottle(fn, wait = THROTTLE_MS) {
    let last = 0;
    let timer = null;
    let lastArgs = null;
    
    const throttled = function (...args) {
        const now = Date.now();
        const remaining = wait - (now - last);
        lastArgs = args;
        
        if (remaining <= 0) {
            if (timer) {
                clearTimeout(timer);
                timer = null;
            }
            last = now;
            fn.apply(this, args);
        } else if (!timer) {
            timer = setTimeout(() => {
                last = Date.now();
                timer = null;
                if (lastArgs) fn.apply(this, lastArgs);
            }, remaining);
        }
    };
    
    throttled.cancel = () => {
        if (timer) {
            clearTimeout(timer);
            timer = null;
        }
        lastArgs = null;
    };
    
    return throttled;
}

/**
 * 拖拽和缩放复用逻辑
 * 
 * 优化说明：
 * - 使用懒加载模式：只在开始拖拽/缩放时添加 document 事件监听器
 * - 结束时立即移除监听器，避免不必要的事件处理开销
 * - 调用者无需手动添加/移除 document 事件监听器
 * 
 * 使用方法：
 * 1. 在组件中调用 useDragResize()
 * 2. 将 startDrag 绑定到标题栏的 @mousedown
 * 3. 将 startResize 绑定到边框的 @mousedown="(e) => startResize(e, 'n')" 等
 * 4. 无需在 onMounted/onUnmounted 中管理 document 事件
 */
export function useDragResize() {

    const isFloating = ref(false);
    
    // 追踪当前是否有活动的监听器
    let dragListenersActive = false;
    let resizeListenersActive = false;

    // 统一封装：通过 appService 发送到指定 routename 的 dock
    const safeForward = (eventName, payloadObj) => {
        const routename = window.__dockRouteName;
        if (!routename) return;
        const app = window.appService;
        if (!app || typeof app.send_message_to_dock !== 'function') return;
        try {
            const payload = JSON.stringify({ event: eventName, routename, ...payloadObj });
            app.send_message_to_dock(routename, payload);
        } catch (err) {
            console.warn('send_message_to_dock error:', err);
        }
    };

    // 拖拽状态管理
    const dragState = ref({
        isDragging: false,
        isResizing: false,
        startX: 0,
        startY: 0,
    });

    const resizeState = ref({
        isResizing: false,
        direction: '',
        startWidth: 0,
        startHeight: 0,
        startX: 0,
        startY: 0,
        startDockX: 0,
        startDockY: 0
    });

    // 节流后的拖拽事件
    const sendDragMoveViaBridge = createThrottle((x, y) => {
        try {
            if (window.dockBridge && typeof window.dockBridge.drag_move === 'function') {
                window.dockBridge.drag_move(Math.floor(x), Math.floor(y));
            }
        } catch (e) { /* ignore */ }
    });

    const emitDragThrottled = createThrottle((deltaX, deltaY) => {
        safeForward('drag', {deltaX, deltaY});
    });

    const sendResizeMoveViaBridge = createThrottle((x, y) => {
        try {
            if (window.dockBridge && typeof window.dockBridge.resize_move === 'function') {
                window.dockBridge.resize_move(Math.floor(x), Math.floor(y));
            }
        } catch (e) {}
    });

    // ========== 拖拽逻辑 ==========
    
    const onDrag = (event) => {
        if (!dragState.value.isDragging) return;

        if (window.dockBridge && typeof window.dockBridge.drag_move === 'function') {
            sendDragMoveViaBridge(event.clientX, event.clientY);
        } else {
            const deltaX = event.clientX - dragState.value.startX;
            const deltaY = event.clientY - dragState.value.startY;
            emitDragThrottled(deltaX, deltaY);
        }
        event.preventDefault();
    };

    const stopDrag = (event) => {
        if (!dragState.value.isDragging) return;

        // 立即移除监听器
        removeDragListeners();

        if (window.dockBridge && typeof window.dockBridge.end_drag === 'function') {
            try { window.dockBridge.end_drag(); } catch (e) { /* ignore */ }
        } else if (event) {
            const deltaX = event.clientX - dragState.value.startX;
            const deltaY = event.clientY - dragState.value.startY;
            safeForward('drag', {deltaX, deltaY});
        }

        dragState.value.isDragging = false;
        dragState.value.startX = 0;
        dragState.value.startY = 0;
        
        sendDragMoveViaBridge.cancel();
        emitDragThrottled.cancel();

        if (event) event.preventDefault();
    };

    const addDragListeners = () => {
        if (dragListenersActive) return;
        document.addEventListener('mousemove', onDrag);
        document.addEventListener('mouseup', stopDrag);
        dragListenersActive = true;
    };

    const removeDragListeners = () => {
        if (!dragListenersActive) return;
        document.removeEventListener('mousemove', onDrag);
        document.removeEventListener('mouseup', stopDrag);
        dragListenersActive = false;
    };

    const startDrag = (event) => {
        if (event.button !== 0) return;
        dragState.value.isDragging = true;
        dragState.value.startX = event.clientX;
        dragState.value.startY = event.clientY;

        // 添加监听器（懒加载）
        addDragListeners();

        if (window.dockBridge && typeof window.dockBridge.start_drag === 'function') {
            try {
                window.dockBridge.start_drag(Math.floor(event.clientX), Math.floor(event.clientY));
            } catch (e) { /* ignore */ }
        } else {
            if (!isFloating.value) {
                isFloating.value = true;
                safeForward('float', {isFloating: true});
            }
        }
        event.preventDefault();
    };

    // ========== 缩放逻辑 ==========

    const onResize = (event) => {
        if (!resizeState.value.isResizing) return;

        if (window.dockBridge && typeof window.dockBridge.resize_move === 'function') {
            sendResizeMoveViaBridge(event.clientX, event.clientY);
        } else {
            const deltaX = event.clientX - resizeState.value.startX;
            const deltaY = event.clientY - resizeState.value.startY;

            let newX = resizeState.value.startDockX;
            let newY = resizeState.value.startDockY;
            let newWidth = resizeState.value.startWidth;
            let newHeight = resizeState.value.startHeight;

            const direction = resizeState.value.direction;

            if (direction.includes('n')) {
                newY = resizeState.value.startDockY + deltaY;
                newHeight = resizeState.value.startHeight - deltaY;
            }
            if (direction.includes('s')) {
                newHeight = resizeState.value.startHeight + deltaY;
            }
            if (direction.includes('w')) {
                newX = resizeState.value.startDockX + deltaX;
                newWidth = resizeState.value.startWidth - deltaX;
            }
            if (direction.includes('e')) {
                newWidth = resizeState.value.startWidth + deltaX;
            }

            safeForward('resize', {
                x: newX,
                y: newY,
                width: newWidth,
                height: newHeight
            });
        }
        event.preventDefault();
    };

    const stopResize = () => {
        if (!resizeState.value.isResizing) return;
        
        // 立即移除监听器
        removeResizeListeners();

        if (window.dockBridge && typeof window.dockBridge.end_resize === 'function') {
            try { window.dockBridge.end_resize(); } catch (e) {}
        }
        resizeState.value.isResizing = false;
        
        sendResizeMoveViaBridge.cancel();
    };

    const addResizeListeners = () => {
        if (resizeListenersActive) return;
        document.addEventListener('mousemove', onResize);
        document.addEventListener('mouseup', stopResize);
        resizeListenersActive = true;
    };

    const removeResizeListeners = () => {
        if (!resizeListenersActive) return;
        document.removeEventListener('mousemove', onResize);
        document.removeEventListener('mouseup', stopResize);
        resizeListenersActive = false;
    };

    const startResize = (event, direction) => {
        if (event.button !== 0) return;

        resizeState.value.isResizing = true;
        resizeState.value.direction = direction;

        const rect = event.currentTarget.parentElement.getBoundingClientRect();
        resizeState.value.startWidth = rect.width;
        resizeState.value.startHeight = rect.height;
        resizeState.value.startDockX = rect.left + window.screenX;
        resizeState.value.startDockY = rect.top + window.screenY;
        resizeState.value.startX = event.clientX;
        resizeState.value.startY = event.clientY;

        // 添加监听器（懒加载）
        addResizeListeners();

        if (window.dockBridge && typeof window.dockBridge.start_resize === 'function') {
            try { window.dockBridge.start_resize(direction, Math.floor(event.clientX), Math.floor(event.clientY)); } catch (e) {}
        }

        event.preventDefault();
    };

    // ========== 清理 ==========

    const cleanup = () => {
        removeDragListeners();
        removeResizeListeners();
        sendDragMoveViaBridge.cancel();
        emitDragThrottled.cancel();
        sendResizeMoveViaBridge.cancel();
    };

    // 组件卸载时自动清理
    onUnmounted(() => {
        cleanup();
    });

    return {
        dragState,
        resizeState,
        startDrag,
        startResize,
        stopDrag,
        onDrag,
        stopResize,
        onResize,
        isFloating,
        cleanup
    };
}
/**
 * Bridge Utility for QWebChannel
 * 封装了与 Python 后端的通信，支持 Promise 调用
 */

export class Bridge {
    /**
     * 等待 WebChannel 就绪
     * @returns {Promise<void>}
     */
    static async waitForChannel() {
        if (window.appService || window.sceneService || window.projectService) return;
        
        if (window.webChannelReady) {
            await window.webChannelReady;
            return;
        }

        // 轮询作为最后的手段 (通常 webChannelReady 应该足够)
        return new Promise((resolve) => {
            const check = () => {
                if (window.appService || window.sceneService || window.projectService) {
                    resolve();
                } else {
                    setTimeout(check, 50);
                }
            };
            check();
        });
    }

    /**
     * 调用后端服务方法
     * @param {string} serviceName - 服务名称 (e.g., 'sceneService', 'appService')
     * @param {string} methodName - 方法名称 (e.g., 'create_actor')
     * @param  {...any} args - 传递给方法的参数
     * @returns {Promise<any>} - 解析后的 JSON 结果
     */
    static async call(serviceName, methodName, ...args) {
        await this.waitForChannel();
        
        const service = window[serviceName];
        if (!service) {
            throw new Error(`Service '${serviceName}' not found.`);
        }
        
        if (typeof service[methodName] !== 'function') {
            throw new Error(`Method '${methodName}' not found in service '${serviceName}'.`);
        }

        return new Promise((resolve, reject) => {
            try {
                // QWebChannel 的机制：最后一个参数如果是函数，则作为回调接收返回值
                service[methodName](...args, (response) => {
                    // 如果没有返回值 (void Slot)，response 可能是 undefined
                    if (response === undefined || response === null) {
                        resolve(null);
                        return;
                    }

                    // 尝试解析 JSON
                    try {
                        const data = typeof response === 'string' ? JSON.parse(response) : response;
                        
                        // 检查标准错误格式 (约定: { "status": "error", "message": "..." } 或 { "type": "error", ... })
                        if (data && (data.status === 'error' || data.type === 'error')) {
                            reject(new Error(data.message || 'Unknown backend error'));
                        } else {
                            resolve(data);
                        }
                    } catch (e) {
                        // 如果不是 JSON，直接返回原始值
                        resolve(response);
                    }
                });
            } catch (e) {
                reject(e);
            }
        });
    }
}

// 快捷访问
export const sceneService = {
    createActor: (sceneName, objPath) => Bridge.call('sceneService', 'create_actor', sceneName, objPath),
    removeActor: (sceneName, actorName) => Bridge.call('sceneService', 'remove_actor', sceneName, actorName),
    createScene: (data) => Bridge.call('sceneService', 'create_scene', data),
    actorOperation: (data) => Bridge.call('sceneService', 'actor_operation', data),
    cameraMove: (data) => Bridge.call('sceneService', 'camera_move', data),
    sunDirection: (data) => Bridge.call('sceneService', 'sun_direction', data),
};

export const projectService = {
    openFileDialog: (sceneName, fileType) => Bridge.call('projectService', 'open_file_dialog', sceneName, fileType),
    sceneSave: (data) => Bridge.call('projectService', 'scene_save', data),
};

export const appService = {
    addDockWidget: (routename, routepath, position, floatposition, size) => 
        Bridge.call('appService', 'add_dock_widget', routename, routepath, position, floatposition, size),
    removeDockWidget: (routename) => Bridge.call('appService', 'remove_dock_widget', routename),
    sendMessageToDock: (routename, jsonData) => Bridge.call('appService', 'send_message_to_dock', routename, jsonData),
    sendCommandToMain: (commandName, commandData) => Bridge.call('appService', 'send_command_to_main', commandName, commandData),
    closeProcess: () => Bridge.call('appService', 'close_process'),
    readLocalFileAsBase64: (filePath) => Bridge.call('appService', 'read_local_file_as_base64', filePath),
};

export const aiService = {
    sendMessageToAI: (payload) => Bridge.call('aiService', 'send_message_to_ai', payload),
    sendMessageToAIStream: (payload) => Bridge.call('aiService', 'send_message_to_ai_stream', payload),
};

export const scriptingService = {
    executePythonCode: (code, mode) => Bridge.call('scriptingService', 'execute_python_code', code, mode),
};

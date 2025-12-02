<script setup>
import { onMounted, onUnmounted } from 'vue'
import InputEventBridge from './components/bridge/InputEventBridge.vue'

let gcTimer = null

onMounted(() => {
  // 每 60 秒触发 JS 垃圾回收（如果环境支持）
  gcTimer = setInterval(() => {
    if (typeof window.gc === 'function') {
      try { window.gc() } catch {}
    }
  }, 60000)
})

onUnmounted(() => {
  if (gcTimer) {
    clearInterval(gcTimer)
    gcTimer = null
  }
})
</script>

<template>
  <InputEventBridge :enabled="true"/>
  <router-view></router-view>
</template>


<style scoped>
</style>

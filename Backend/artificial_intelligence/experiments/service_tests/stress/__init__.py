"""
压力测试模块

测试各服务在高负载下的表现。

包含以下测试文件：
- test_stress_image.py: 图像服务压力测试
  - 批量请求（50-100 并发）
  - 持续负载测试
  - 突发负载测试
  - 错误恢复能力测试

- test_stress_session.py: Session 压力测试
  - Session 创建速率
  - 并发 Session 限制
  - Session 清理

- test_stress_mixed.py: 混合服务压力测试
  - 多服务并发资源隔离

- test_stress_resource.py: 资源耗尽测试
  - 内存压力测试
  - 线程池恢复测试
"""

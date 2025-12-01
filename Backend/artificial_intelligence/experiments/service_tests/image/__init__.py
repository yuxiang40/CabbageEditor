"""
图像服务测试模块

包含以下测试类别：
- 边界测试 (boundary): test_boundary_*.py
  - test_boundary_prompt.py: Prompt 边界测试
  - test_boundary_params.py: Aspect Ratio 和 Image Size 边界测试
  - test_boundary_urls.py: Image URLs 边界测试
  - test_boundary_session.py: Session ID 边界测试
  - test_boundary_payload.py: Payload 结构和错误处理边界测试

- 并发测试 (concurrent): test_concurrent_*.py
  - test_concurrent_same_session.py: 同 Session 并发测试
  - test_concurrent_cross_session.py: 跨 Session 并发测试
  - test_concurrent_threadpool.py: 线程池相关测试
  - test_concurrent_manager.py: SessionConcurrencyManager 单元测试
"""

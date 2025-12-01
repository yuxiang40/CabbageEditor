# AI 服务并发与边界测试套件

本目录包含 AI 服务的全面测试套件，覆盖并发能力测试和边界条件检测。

## 📁 文件结构

```
service_tests/
├── conftest.py              # 测试基础设施（fixtures、Mock 工厂、度量收集器）
├── pytest.ini               # pytest 配置
├── run_tests.py             # 测试运行脚本
├── README.md                # 本文档
│
├── test_concurrent_image.py # 图像服务并发测试
├── test_boundary_image.py   # 图像服务边界测试
├── test_stress_services.py  # 压力测试模块
├── test_other_media_services.py # 其他媒体服务测试
│
├── test_business_flow.py    # 业务流程测试（已存在）
├── test_error_handling.py   # 错误处理测试（已存在）
├── test_json_structure.py   # JSON 结构测试（已存在）
└── reports/                 # 测试报告输出目录
```

## 🚀 快速开始

### 安装依赖

```bash
pip install pytest pytest-html pytest-cov pytest-xdist pytest-timeout
```

### 运行测试

```bash
# 进入测试目录
cd Backend/artificial_intelligence/experiments/service_tests

# 运行所有测试
python run_tests.py

# 快速测试（排除慢速测试）
python run_tests.py --fast

# 只运行图像服务测试
python run_tests.py --image

# 只运行并发测试
python run_tests.py --concurrent

# 只运行边界测试
python run_tests.py --boundary

# 运行压力测试
python run_tests.py --stress

# 生成 HTML 报告
python run_tests.py --html

# 生成覆盖率报告
python run_tests.py --coverage

# 并行运行
python run_tests.py --parallel -w 4
```

### 直接使用 pytest

```bash
# 运行所有测试
pytest -v

# 运行特定文件
pytest test_concurrent_image.py -v

# 运行特定测试类
pytest test_concurrent_image.py::TestImageConcurrencySameSession -v

# 按标记过滤
pytest -m "concurrent and image" -v
pytest -m "boundary" -v
pytest -m "not slow" -v

# 生成报告
pytest --html=reports/report.html --self-contained-html
pytest --cov=Backend.artificial_intelligence.service --cov-report=html
```

## 📋 测试分类

### 按测试类型

| 标记 | 说明 | 预计耗时 |
|------|------|----------|
| `concurrent` | 并发测试 | 中等 |
| `boundary` | 边界测试 | 快速 |
| `stress` | 压力测试 | 较长 |
| `slow` | 慢速测试 | 较长 |

### 按服务类型

| 标记 | 说明 |
|------|------|
| `image` | 图像生成服务 |
| `video` | 视频生成服务 |
| `music` | 音乐生成服务 |
| `speech` | 语音合成服务 |
| `text` | 文本生成服务 |

## 🧪 测试覆盖范围

### 图像服务并发测试 (`test_concurrent_image.py`)

- **同 Session 并发**
  - 顺序请求基准测试
  - 无限制并发请求
  - 有限制并发请求（信号量控制）
  - 信号量超时测试

- **跨 Session 并发**
  - 多 Session 并行请求
  - Session 隔离性验证

- **线程池测试**
  - 线程池饱和测试
  - 错误处理并发测试

- **真实服务场景**
  - 完整服务链并发调用
  - 突发请求测试

### 图像服务边界测试 (`test_boundary_image.py`)

- **Prompt 边界**
  - 空 prompt
  - 仅空白字符
  - 超长 prompt
  - 特殊字符
  - 缺少 prompt part
  - null prompt

- **Aspect Ratio 边界**
  - 有效比例值
  - 无效比例值
  - 大小写敏感性

- **Image Size 边界**
  - 有效尺寸（1K/2K/4K）
  - 无效尺寸

- **Image URLs 边界**
  - 有效 URL
  - 空列表
  - 无效 URL
  - 多图输入
  - 大量图片

- **Session ID 边界**
  - 有效 ID
  - 空 ID
  - 超长 ID
  - 特殊字符

- **Payload 结构边界**
  - 空 payload
  - null payload
  - JSON 字符串
  - 缺少字段

- **错误处理边界**
  - 客户端错误
  - 功能禁用
  - 缺少 provider

### 压力测试 (`test_stress_services.py`)

- **批量请求**
  - 50 并发请求
  - 100 并发请求

- **持续负载**
  - 30 秒持续负载（10 RPS）

- **突发负载**
  - 200 突发请求

- **错误恢复**
  - 20% 错误率下的稳定性

- **Session 压力**
  - 500 Session 创建速率
  - 并发 Session 限制
  - Session 清理

- **混合服务**
  - 5 种服务同时并发

- **资源耗尽**
  - 内存压力测试
  - 线程池恢复测试

### 其他媒体服务 (`test_other_media_services.py`)

- **视频服务**
  - 并发请求
  - 空 prompt / 缺少图片 / 无效分辨率

- **音乐服务**
  - 并发请求
  - 空 prompt / 各种风格

- **语音服务**
  - 并发请求
  - 空文本 / 超长文本 / 语音类型 / 语速

- **文本服务**
  - 并发请求
  - 空指令 / 文本类型 / 超长指令

- **跨服务**
  - 错误 interface_type
  - 畸形 payload

## 📊 度量收集

测试套件提供详细的度量收集：

```python
ConcurrencyMetrics:
  - total_requests      # 总请求数
  - successful_requests # 成功请求数
  - failed_requests     # 失败请求数
  - timeout_requests    # 超时请求数
  - rejected_requests   # 被拒绝请求数
  - peak_concurrent     # 峰值并发
  - min/max/avg_latency # 延迟统计
  - p95/p99_latency     # 百分位延迟
  - success_rate        # 成功率

StressTestResult:
  - throughput          # 吞吐量 (req/s)
  - latency 统计        # 延迟百分位
  - errors_sample       # 错误样本
```

## 🔧 配置选项

### pytest.ini 配置

```ini
[pytest]
timeout = 300           # 单测试超时
log_cli = true          # 显示日志
log_cli_level = INFO    # 日志级别
```

### 环境变量

```bash
# 服务器线程池大小
export AI_MAX_WORKERS=10

# 文件注册表线程池
export FILE_REGISTRY_WORKERS=8
```

## 🐛 常见问题

### Q: 测试运行很慢？

使用 `--fast` 排除慢速测试：
```bash
python run_tests.py --fast
```

### Q: 如何只运行失败的测试？

```bash
python run_tests.py --last-failed
# 或
pytest --lf
```

### Q: 如何调试单个测试？

```bash
pytest test_concurrent_image.py::TestImageConcurrencySameSession::test_semaphore_timeout -v -s
```

### Q: 如何查看详细日志？

```bash
pytest -v --log-cli-level=DEBUG
```

## 📈 性能基准

基于 Mock 客户端的参考数据：

| 测试场景 | 请求数 | 预期吞吐量 | 预期成功率 |
|----------|--------|-----------|-----------|
| 批量 50 | 50 | >100 req/s | >95% |
| 批量 100 | 100 | >80 req/s | >90% |
| 持续负载 | ~300 | 10 req/s | >90% |
| 突发负载 | 200 | >50 req/s | >85% |

*注：实际性能取决于系统资源和 Mock 延迟配置*

## 🔄 持续集成

### GitHub Actions 示例

```yaml
- name: Run AI Service Tests
  run: |
    cd Backend/artificial_intelligence/experiments/service_tests
    python run_tests.py --fast --junit
    
- name: Upload Test Report
  uses: actions/upload-artifact@v3
  with:
    name: test-report
    path: Backend/artificial_intelligence/experiments/service_tests/reports/
```

## 📝 贡献指南

添加新测试时：

1. 使用适当的标记（`@pytest.mark.concurrent` 等）
2. 继承或使用 `conftest.py` 中的 fixtures
3. 使用 `MockClientFactory` 创建 Mock 客户端
4. 收集并报告度量数据
5. 更新本 README

"""
测试度量数据类

包含并发测试和压力测试的度量收集器。
"""

import json
import time
import threading
import statistics
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class ConcurrencyMetrics:
    """并发测试度量收集器"""

    total_requests: int = 0
    successful_requests: int = 0
    failed_requests: int = 0
    timeout_requests: int = 0
    rejected_requests: int = 0  # 被并发限制拒绝

    # 时间度量
    min_latency: float = float("inf")
    max_latency: float = 0.0
    total_latency: float = 0.0
    latencies: List[float] = field(default_factory=list)

    # 并发度量
    peak_concurrent: int = 0
    current_concurrent: int = 0
    _concurrent_lock: threading.Lock = field(default_factory=threading.Lock)

    # 错误记录
    errors: List[Dict[str, Any]] = field(default_factory=list)

    def record_start(self) -> float:
        """记录请求开始，返回开始时间"""
        with self._concurrent_lock:
            self.total_requests += 1
            self.current_concurrent += 1
            if self.current_concurrent > self.peak_concurrent:
                self.peak_concurrent = self.current_concurrent
        return time.time()

    def record_success(self, start_time: float) -> None:
        """记录成功请求"""
        latency = time.time() - start_time
        with self._concurrent_lock:
            self.successful_requests += 1
            self.current_concurrent -= 1
            self._update_latency(latency)

    def record_failure(self, start_time: float, error: Exception) -> None:
        """记录失败请求"""
        latency = time.time() - start_time
        with self._concurrent_lock:
            self.failed_requests += 1
            self.current_concurrent -= 1
            self._update_latency(latency)
            self.errors.append(
                {
                    "type": type(error).__name__,
                    "message": str(error),
                    "latency": latency,
                }
            )

    def record_timeout(self, start_time: float) -> None:
        """记录超时请求"""
        latency = time.time() - start_time
        with self._concurrent_lock:
            self.timeout_requests += 1
            self.current_concurrent -= 1
            self._update_latency(latency)

    def record_rejected(self) -> None:
        """记录被拒绝的请求"""
        with self._concurrent_lock:
            self.rejected_requests += 1
            self.total_requests += 1

    def _update_latency(self, latency: float) -> None:
        """更新延迟统计（需在锁内调用）"""
        self.latencies.append(latency)
        self.total_latency += latency
        if latency < self.min_latency:
            self.min_latency = latency
        if latency > self.max_latency:
            self.max_latency = latency

    @property
    def avg_latency(self) -> float:
        """平均延迟"""
        if not self.latencies:
            return 0.0
        return self.total_latency / len(self.latencies)

    @property
    def p95_latency(self) -> float:
        """P95 延迟"""
        if not self.latencies:
            return 0.0
        sorted_latencies = sorted(self.latencies)
        idx = int(len(sorted_latencies) * 0.95)
        return sorted_latencies[min(idx, len(sorted_latencies) - 1)]

    @property
    def p99_latency(self) -> float:
        """P99 延迟"""
        if not self.latencies:
            return 0.0
        sorted_latencies = sorted(self.latencies)
        idx = int(len(sorted_latencies) * 0.99)
        return sorted_latencies[min(idx, len(sorted_latencies) - 1)]

    @property
    def success_rate(self) -> float:
        """成功率"""
        if self.total_requests == 0:
            return 0.0
        return self.successful_requests / self.total_requests

    def summary(self) -> Dict[str, Any]:
        """返回统计摘要"""
        return {
            "total_requests": self.total_requests,
            "successful_requests": self.successful_requests,
            "failed_requests": self.failed_requests,
            "timeout_requests": self.timeout_requests,
            "rejected_requests": self.rejected_requests,
            "success_rate": f"{self.success_rate:.2%}",
            "peak_concurrent": self.peak_concurrent,
            "latency": {
                "min": (
                    f"{self.min_latency:.3f}s"
                    if self.min_latency != float("inf")
                    else "N/A"
                ),
                "max": f"{self.max_latency:.3f}s",
                "avg": f"{self.avg_latency:.3f}s",
                "p95": f"{self.p95_latency:.3f}s",
                "p99": f"{self.p99_latency:.3f}s",
            },
            "errors": self.errors[:10],  # 只返回前10个错误
        }

    def __str__(self) -> str:
        return json.dumps(self.summary(), indent=2, ensure_ascii=False)


@dataclass
class StressTestResult:
    """压力测试结果"""

    test_name: str
    total_requests: int
    successful_requests: int
    failed_requests: int
    total_duration: float

    # 延迟统计
    latencies: List[float] = field(default_factory=list)

    # 错误统计
    errors: List[Dict[str, Any]] = field(default_factory=list)

    # 吞吐量
    @property
    def throughput(self) -> float:
        """请求/秒"""
        if self.total_duration <= 0:
            return 0.0
        return self.total_requests / self.total_duration

    @property
    def success_rate(self) -> float:
        """成功率"""
        if self.total_requests <= 0:
            return 0.0
        return self.successful_requests / self.total_requests

    @property
    def avg_latency(self) -> float:
        """平均延迟"""
        if not self.latencies:
            return 0.0
        return statistics.mean(self.latencies)

    @property
    def p50_latency(self) -> float:
        """P50 延迟"""
        if not self.latencies:
            return 0.0
        return statistics.median(self.latencies)

    @property
    def p95_latency(self) -> float:
        """P95 延迟"""
        if not self.latencies:
            return 0.0
        sorted_lat = sorted(self.latencies)
        idx = int(len(sorted_lat) * 0.95)
        return sorted_lat[min(idx, len(sorted_lat) - 1)]

    @property
    def p99_latency(self) -> float:
        """P99 延迟"""
        if not self.latencies:
            return 0.0
        sorted_lat = sorted(self.latencies)
        idx = int(len(sorted_lat) * 0.99)
        return sorted_lat[min(idx, len(sorted_lat) - 1)]

    @property
    def std_latency(self) -> float:
        """延迟标准差"""
        if len(self.latencies) < 2:
            return 0.0
        return statistics.stdev(self.latencies)

    def summary(self) -> Dict[str, Any]:
        """返回摘要"""
        return {
            "test_name": self.test_name,
            "total_requests": self.total_requests,
            "successful_requests": self.successful_requests,
            "failed_requests": self.failed_requests,
            "success_rate": f"{self.success_rate:.2%}",
            "total_duration": f"{self.total_duration:.2f}s",
            "throughput": f"{self.throughput:.1f} req/s",
            "latency": {
                "avg": f"{self.avg_latency:.3f}s",
                "p50": f"{self.p50_latency:.3f}s",
                "p95": f"{self.p95_latency:.3f}s",
                "p99": f"{self.p99_latency:.3f}s",
                "std": f"{self.std_latency:.3f}s",
            },
            "errors_sample": self.errors[:5],  # 只显示前 5 个错误
        }

    def __str__(self) -> str:
        return json.dumps(self.summary(), indent=2, ensure_ascii=False)


@dataclass
class RequestResult:
    """单个请求的结果"""

    success: bool
    response: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    latency: float = 0.0
    session_id: str = ""
    request_id: int = 0

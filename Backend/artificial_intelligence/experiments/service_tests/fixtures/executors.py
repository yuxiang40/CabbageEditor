"""
并发测试执行器

提供并发和批量执行测试任务的工具类。
"""

import time
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Callable, Dict, List

from .metrics import ConcurrencyMetrics, RequestResult

logger = logging.getLogger(__name__)


class ConcurrentExecutor:
    """并发测试执行器"""

    def __init__(self, max_workers: int = 10):
        self.max_workers = max_workers
        self.metrics = ConcurrencyMetrics()

    def execute_concurrent(
        self,
        task_fn: Callable[[], RequestResult],
        num_requests: int,
        ramp_up_time: float = 0.0,
    ) -> List[RequestResult]:
        """并发执行任务

        Args:
            task_fn: 任务函数，返回 RequestResult
            num_requests: 请求数量
            ramp_up_time: 渐进启动时间（秒），0 表示立即全部启动

        Returns:
            结果列表
        """
        results: List[RequestResult] = []

        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            futures = []

            for i in range(num_requests):
                if ramp_up_time > 0:
                    # 渐进启动
                    delay = (ramp_up_time / num_requests) * i
                    time.sleep(delay)

                future = executor.submit(self._execute_single, task_fn, i)
                futures.append(future)

            for future in as_completed(futures):
                try:
                    result = future.result()
                    results.append(result)
                except Exception as e:
                    logger.error(f"任务执行异常: {e}")

        return results

    def _execute_single(
        self,
        task_fn: Callable[[], RequestResult],
        request_id: int,
    ) -> RequestResult:
        """执行单个任务并记录度量"""
        start_time = self.metrics.record_start()

        try:
            result = task_fn()
            result.request_id = request_id
            result.latency = time.time() - start_time

            if result.success:
                self.metrics.record_success(start_time)
            else:
                self.metrics.record_failure(
                    start_time, Exception(result.error or "Unknown error")
                )

            return result
        except Exception as e:
            self.metrics.record_failure(start_time, e)
            return RequestResult(
                success=False,
                error=str(e),
                latency=time.time() - start_time,
                request_id=request_id,
            )

    def execute_batch_sessions(
        self,
        task_fn: Callable[[str], RequestResult],
        session_ids: List[str],
        requests_per_session: int = 1,
    ) -> Dict[str, List[RequestResult]]:
        """按 session 批量执行任务

        Args:
            task_fn: 任务函数，接收 session_id，返回 RequestResult
            session_ids: session ID 列表
            requests_per_session: 每个 session 的请求数

        Returns:
            {session_id: [RequestResult, ...]}
        """
        results: Dict[str, List[RequestResult]] = {sid: [] for sid in session_ids}

        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            futures = {}

            for session_id in session_ids:
                for i in range(requests_per_session):
                    future = executor.submit(
                        self._execute_single,
                        lambda sid=session_id: task_fn(sid),
                        i,
                    )
                    futures[future] = session_id

            for future in as_completed(futures):
                session_id = futures[future]
                try:
                    result = future.result()
                    result.session_id = session_id
                    results[session_id].append(result)
                except Exception as e:
                    logger.error(f"Session {session_id} 任务异常: {e}")

        return results

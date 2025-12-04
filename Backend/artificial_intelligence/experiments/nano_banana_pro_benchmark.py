"""
nano-banana-pro API 压力测试脚本

每分钟请求50次 nano-banana-pro 图像生成 API
即每 1.2 秒发送一次请求

使用方式:
    python -m Backend.artificial_intelligence.experiments.nano_banana_pro_benchmark
    
或直接运行:
    python Backend/artificial_intelligence/experiments/nano_banana_pro_benchmark.py
"""

from __future__ import annotations

import asyncio
import time
import logging
import statistics
from dataclasses import dataclass, field
from typing import List, Optional
from datetime import datetime

import httpx

from Backend.artificial_intelligence.config.ai_config import get_ai_config

# 从配置中读取 API Key
_ai_config = get_ai_config()
_lingya_provider = _ai_config.providers.get("lingya")
_siliconflow_provider = _ai_config.providers.get("siliconflow")

# 配置
LINGYA_BASE_URL = "https://api.lingyaai.cn/v1/images/generations"
LINGYA_API_KEY = _lingya_provider.api_key if _lingya_provider else ""
MODEL_NAME = "nano-banana-pro"

# VLM 验证配置 (使用 siliconflow)
SILICONFLOW_BASE_URL = "https://api.siliconflow.cn/v1"
SILICONFLOW_API_KEY = _siliconflow_provider.api_key if _siliconflow_provider else ""
VLM_MODEL = "Qwen/Qwen2.5-VL-72B-Instruct"  # 视觉语言模型

# 测试参数
REQUESTS_PER_MINUTE = 50
INTERVAL_SECONDS = 60.0 / REQUESTS_PER_MINUTE  # 1.2 秒/请求
DEFAULT_DURATION_MINUTES = 5  # 默认运行时长
DEFAULT_BURST_COUNT = 20  # 默认并发数量

# 测试用提示词列表
TEST_PROMPTS = [
    "一只白色的柴犬在雪地里奔跑",
    "蒸汽朋克风格的巨型飞艇停靠在码头",
    "中国水彩画风格的江南古镇",
    "一碗热腾腾的日式拉面特写",
    "银河系中心的黑洞吞噬星云",
    "韩系插画风格的短发女孩侧脸",
    "孟菲斯风格的抽象音乐海报",
    "90年代街机游戏的像素战斗场面",
    "梵高星空风格的薰衣草花田",
    "北欧极简风格的白色客厅",
    "一只橙色锦鲤在荷塘中游动",
    "废土末日风格的破败城市街道",
    "敦煌壁画风格的飞天仙女",
    "一杯珍珠奶茶的广告摄影",
    "木星大红斑的近距离观测图",
    "新海诚风格的夏日云朵",
    "波普艺术风格的猫头鹰",
    "8bit像素风的中世纪城堡",
    "莫奈睡莲风格的紫色花园",
    "日式侘寂风格的茶室一角",
]

# 日志配置
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)


@dataclass
class RequestResult:
    """单次请求结果"""
    request_id: int
    success: bool
    latency_ms: float
    prompt: str
    image_url: Optional[str] = None
    error_message: Optional[str] = None
    timestamp: datetime = field(default_factory=datetime.now)
    # VLM 验证相关
    vlm_verified: Optional[bool] = None  # VLM 是否验证通过
    vlm_description: Optional[str] = None  # VLM 对图片的描述
    vlm_match_score: Optional[str] = None  # VLM 评分（符合/部分符合/不符合）


@dataclass
class BenchmarkStats:
    """压测统计信息"""
    total_requests: int = 0
    successful_requests: int = 0
    failed_requests: int = 0
    latencies: List[float] = field(default_factory=list)
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    # VLM 验证统计
    vlm_verified_count: int = 0
    vlm_failed_count: int = 0
    vlm_partial_count: int = 0
    
    def add_result(self, result: RequestResult):
        self.total_requests += 1
        if result.success:
            self.successful_requests += 1
            self.latencies.append(result.latency_ms)
        else:
            self.failed_requests += 1
        
        # 统计 VLM 验证结果
        if result.vlm_match_score == "符合":
            self.vlm_verified_count += 1
        elif result.vlm_match_score == "部分符合":
            self.vlm_partial_count += 1
        elif result.vlm_match_score == "不符合":
            self.vlm_failed_count += 1
    
    @property
    def success_rate(self) -> float:
        if self.total_requests == 0:
            return 0.0
        return self.successful_requests / self.total_requests * 100
    
    @property
    def avg_latency(self) -> float:
        if not self.latencies:
            return 0.0
        return statistics.mean(self.latencies)
    
    @property
    def p50_latency(self) -> float:
        if not self.latencies:
            return 0.0
        return statistics.median(self.latencies)
    
    @property
    def p95_latency(self) -> float:
        if len(self.latencies) < 2:
            return self.avg_latency
        sorted_latencies = sorted(self.latencies)
        idx = int(len(sorted_latencies) * 0.95)
        return sorted_latencies[min(idx, len(sorted_latencies) - 1)]
    
    @property
    def p99_latency(self) -> float:
        if len(self.latencies) < 2:
            return self.avg_latency
        sorted_latencies = sorted(self.latencies)
        idx = int(len(sorted_latencies) * 0.99)
        return sorted_latencies[min(idx, len(sorted_latencies) - 1)]
    
    def print_summary(self, include_vlm: bool = False):
        duration = (self.end_time - self.start_time).total_seconds() if self.start_time and self.end_time else 0
        actual_rpm = self.total_requests / (duration / 60) if duration > 0 else 0
        
        print("\n" + "=" * 60)
        print("📊 nano-banana-pro API 压测报告")
        print("=" * 60)
        print(f"⏱️  测试时长: {duration:.1f} 秒")
        print(f"📈 实际 RPM: {actual_rpm:.1f} 请求/分钟")
        print("-" * 60)
        print(f"📤 总请求数: {self.total_requests}")
        print(f"✅ 成功请求: {self.successful_requests}")
        print(f"❌ 失败请求: {self.failed_requests}")
        print(f"📊 成功率: {self.success_rate:.1f}%")
        print("-" * 60)
        if self.latencies:
            print(f"⏱️  平均延迟: {self.avg_latency:.0f} ms")
            print(f"⏱️  P50 延迟: {self.p50_latency:.0f} ms")
            print(f"⏱️  P95 延迟: {self.p95_latency:.0f} ms")
            print(f"⏱️  P99 延迟: {self.p99_latency:.0f} ms")
            print(f"⏱️  最小延迟: {min(self.latencies):.0f} ms")
            print(f"⏱️  最大延迟: {max(self.latencies):.0f} ms")
        
        # VLM 验证统计
        if include_vlm:
            total_vlm = self.vlm_verified_count + self.vlm_partial_count + self.vlm_failed_count
            if total_vlm > 0:
                print("-" * 60)
                print("🔍 VLM 图像内容验证")
                print(f"✅ 完全符合: {self.vlm_verified_count}")
                print(f"⚠️  部分符合: {self.vlm_partial_count}")
                print(f"❌ 不符合: {self.vlm_failed_count}")
                vlm_pass_rate = (self.vlm_verified_count + self.vlm_partial_count) / total_vlm * 100
                print(f"📊 VLM验证通过率: {vlm_pass_rate:.1f}%")
        
        print("=" * 60)


class NanoBananaProBenchmark:
    """nano-banana-pro API 压测客户端"""
    
    def __init__(
        self,
        base_url: str = LINGYA_BASE_URL,
        api_key: str = LINGYA_API_KEY,
        model: str = MODEL_NAME,
        enable_vlm_verify: bool = False,
    ):
        self.base_url = base_url
        self.api_key = api_key
        self.model = model
        self.headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        self.stats = BenchmarkStats()
        self.request_counter = 0
        self.enable_vlm_verify = enable_vlm_verify
        # 共享的异步 HTTP 客户端（高并发连接池）
        self._client: Optional[httpx.AsyncClient] = None
        # VLM 客户端
        self._vlm_client: Optional[httpx.AsyncClient] = None
    
    async def _get_client(self) -> httpx.AsyncClient:
        """获取共享的 AsyncClient（延迟初始化）"""
        if self._client is None:
            self._client = httpx.AsyncClient(
                timeout=120.0,
                limits=httpx.Limits(
                    max_connections=100,  # 最大连接数
                    max_keepalive_connections=50,  # 保持连接数
                ),
            )
        return self._client
    
    async def _get_vlm_client(self) -> httpx.AsyncClient:
        """获取 VLM 验证用的 AsyncClient"""
        if self._vlm_client is None:
            self._vlm_client = httpx.AsyncClient(
                timeout=60.0,
                limits=httpx.Limits(
                    max_connections=20,
                    max_keepalive_connections=10,
                ),
            )
        return self._vlm_client
    
    async def close(self):
        """关闭 HTTP 客户端"""
        if self._client:
            await self._client.aclose()
            self._client = None
        if self._vlm_client:
            await self._vlm_client.aclose()
            self._vlm_client = None
    
    async def verify_image_with_vlm(self, image_url: str, prompt: str) -> tuple[str, str]:
        """使用 VLM 验证生成的图片是否符合提示词
        
        返回: (match_score, description)
            match_score: "符合" / "部分符合" / "不符合"
            description: VLM 对图片的描述
        """
        vlm_prompt = f"""图片是否符合"{prompt}"？只回答：符合/部分符合/不符合"""

        try:
            client = await self._get_vlm_client()
            response = await client.post(
                f"{SILICONFLOW_BASE_URL}/chat/completions",
                headers={
                    "Authorization": f"Bearer {SILICONFLOW_API_KEY}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": VLM_MODEL,
                    "messages": [
                        {
                            "role": "user",
                            "content": [
                                {"type": "image_url", "image_url": {"url": image_url}},
                                {"type": "text", "text": vlm_prompt},
                            ],
                        }
                    ],
                    "max_tokens": 20,
                },
            )
            
            if response.status_code == 200:
                data = response.json()
                vlm_response = data["choices"][0]["message"]["content"]
                
                # 解析匹配程度 - 使用正则匹配独立词汇，避免子串误判
                import re
                if re.search(r'(?<!分)(?<!不)符合', vlm_response):
                    # 匹配"符合"但前面不是"分"（部分符合）或"不"（不符合）
                    match_score = "符合"
                elif "部分符合" in vlm_response:
                    match_score = "部分符合"
                elif "不符合" in vlm_response:
                    match_score = "不符合"
                else:
                    match_score = "未知"
                
                return match_score, vlm_response
            else:
                logger.error(f"VLM 验证失败: HTTP {response.status_code}")
                return "验证失败", f"HTTP {response.status_code}"
                
        except Exception as e:
            logger.error(f"VLM 验证异常: {e}")
            return "验证失败", str(e)
        
    async def send_request(self, prompt: str) -> RequestResult:
        """发送单次图像生成请求"""
        self.request_counter += 1
        request_id = self.request_counter
        
        payload = {
            "model": self.model,
            "prompt": prompt,
            "response_format": "url",
            "aspect_ratio": "1:1",
            "image_size": "1K",
        }
        
        start_time = time.perf_counter()
        
        try:
            client = await self._get_client()
            response = await client.post(
                self.base_url,
                json=payload,
                headers=self.headers,
            )
            
            latency_ms = (time.perf_counter() - start_time) * 1000
            
            if response.status_code == 200:
                try:
                    data = response.json()
                    logger.debug(f"[#{request_id:03d}] API响应数据: {data}")
                    
                    # 检查 API 返回的错误
                    if "error" in data:
                        error_info = data["error"]
                        error_msg = error_info.get("message", "未知错误")
                        error_code = error_info.get("code", "unknown")
                        logger.error(
                            f"[#{request_id:03d}] ❌ API错误 | {error_code}: {error_msg}"
                        )
                        result = RequestResult(
                            request_id=request_id,
                            success=False,
                            latency_ms=latency_ms,
                            prompt=prompt,
                            error_message=f"API错误 [{error_code}]: {error_msg}",
                        )
                        self.stats.add_result(result)
                        return result
                        
                except Exception as json_err:
                    # JSON 解析失败，记录原始响应用于调试
                    raw_text = response.text
                    logger.error(
                        f"[#{request_id:03d}] ❌ JSON解析失败 | "
                        f"响应长度: {len(raw_text)} | 错误: {json_err}"
                    )
                    # 记录响应的前后部分用于调试
                    if len(raw_text) > 200:
                        logger.debug(f"响应开头: {raw_text[:100]}")
                        logger.debug(f"响应结尾: {raw_text[-100:]}")
                    else:
                        logger.debug(f"完整响应: {raw_text}")
                    
                    result = RequestResult(
                        request_id=request_id,
                        success=False,
                        latency_ms=latency_ms,
                        prompt=prompt,
                        error_message=f"JSON解析失败: {json_err}",
                    )
                    self.stats.add_result(result)
                    return result
                
                images = data.get("data", [])
                image_url = images[0].get("url") if images else None
                
                result = RequestResult(
                    request_id=request_id,
                    success=True,
                    latency_ms=latency_ms,
                    prompt=prompt,
                    image_url=image_url,
                )
                logger.info(
                    f"[#{request_id:03d}] ✅ 成功 | 延迟: {latency_ms:.0f}ms | "
                    f"提示词: {prompt[:20]}..."
                )
                
                # VLM 验证（如果启用）
                if self.enable_vlm_verify and image_url:
                    logger.info(f"[#{request_id:03d}] 🔍 开始 VLM 验证...")
                    match_score, vlm_desc = await self.verify_image_with_vlm(image_url, prompt)
                    result.vlm_match_score = match_score
                    result.vlm_description = vlm_desc
                    result.vlm_verified = match_score in ("符合", "部分符合")
                    
                    # 输出 VLM 验证结果
                    if match_score == "符合":
                        logger.info(f"[#{request_id:03d}] 🔍 VLM验证: ✅ {match_score}")
                    elif match_score == "部分符合":
                        logger.info(f"[#{request_id:03d}] 🔍 VLM验证: ⚠️ {match_score}")
                    else:
                        logger.warning(f"[#{request_id:03d}] 🔍 VLM验证: ❌ {match_score}")
                    # 打印详细信息
                    logger.info(f"    提示词: {prompt}")
                    logger.info(f"    图片URL: {image_url}")
                    logger.info(f"    VLM完整输出:\n{vlm_desc}")
            else:
                error_text = response.text[:200]
                result = RequestResult(
                    request_id=request_id,
                    success=False,
                    latency_ms=latency_ms,
                    prompt=prompt,
                    error_message=f"HTTP {response.status_code}: {error_text}",
                )
                logger.warning(
                    f"[#{request_id:03d}] ❌ 失败 | HTTP {response.status_code} | "
                    f"延迟: {latency_ms:.0f}ms"
                )
                    
        except Exception as e:
            latency_ms = (time.perf_counter() - start_time) * 1000
            result = RequestResult(
                request_id=request_id,
                success=False,
                latency_ms=latency_ms,
                prompt=prompt,
                error_message=str(e),
            )
            logger.error(f"[#{request_id:03d}] ❌ 异常 | {e}")
        
        self.stats.add_result(result)
        return result
    
    async def run_benchmark(
        self,
        duration_minutes: float = DEFAULT_DURATION_MINUTES,
        requests_per_minute: int = REQUESTS_PER_MINUTE,
    ):
        """运行压测
        
        Args:
            duration_minutes: 测试持续时间（分钟）
            requests_per_minute: 每分钟请求数
        """
        interval = 60.0 / requests_per_minute
        total_requests = int(duration_minutes * requests_per_minute)
        
        print("\n" + "=" * 60)
        print("🚀 nano-banana-pro API 压力测试")
        print("=" * 60)
        print(f"🎯 目标: {requests_per_minute} 请求/分钟 (间隔 {interval:.2f}秒)")
        print(f"⏱️  计划时长: {duration_minutes} 分钟")
        print(f"📤 预计请求: {total_requests} 次")
        print(f"🔗 API 地址: {self.base_url}")
        print(f"🤖 模型: {self.model}")
        print("=" * 60 + "\n")
        
        self.stats.start_time = datetime.now()
        
        prompt_index = 0
        for i in range(total_requests):
            # 循环使用测试提示词
            prompt = TEST_PROMPTS[prompt_index % len(TEST_PROMPTS)]
            prompt_index += 1
            
            # 发送请求（不等待结果，继续下一个）
            asyncio.create_task(self.send_request(prompt))
            
            # 按照指定间隔等待
            if i < total_requests - 1:
                await asyncio.sleep(interval)
        
        # 等待所有请求完成（给最后的请求一些时间）
        logger.info("等待最后的请求完成...")
        await asyncio.sleep(30)
        
        self.stats.end_time = datetime.now()
        self.stats.print_summary()

    async def run_burst(self, count: int = 50):
        """一次性并发发送所有请求，等待全部完成
        
        Args:
            count: 并发请求数量
        """
        print("\n" + "=" * 60)
        print("🚀 nano-banana-pro API 并发测试 (Burst Mode)")
        print("=" * 60)
        print(f"📤 并发请求数: {count}")
        print(f"🔗 API 地址: {self.base_url}")
        print(f"🤖 模型: {self.model}")
        print("=" * 60 + "\n")
        
        self.stats.start_time = datetime.now()
        
        # 创建所有请求任务
        tasks = []
        for i in range(count):
            prompt = TEST_PROMPTS[i % len(TEST_PROMPTS)]
            tasks.append(self.send_request(prompt))
        
        # 一次性发送所有请求，等待全部完成
        logger.info(f"同时发送 {count} 个请求...")
        await asyncio.gather(*tasks)
        
        self.stats.end_time = datetime.now()
        self.stats.print_summary(include_vlm=self.enable_vlm_verify)
        
        # 关闭客户端
        await self.close()
    
    async def run_single_test(self) -> RequestResult:
        """运行单次测试请求"""
        result = await self.send_request(TEST_PROMPTS[0])
        await self.close()
        return result


async def main():
    """主入口"""
    import argparse
    
    parser = argparse.ArgumentParser(
        description="nano-banana-pro API 压力测试工具"
    )
    parser.add_argument(
        "-d", "--duration",
        type=float,
        default=DEFAULT_DURATION_MINUTES,
        help=f"测试持续时间（分钟），默认 {DEFAULT_DURATION_MINUTES}",
    )
    parser.add_argument(
        "-r", "--rpm",
        type=int,
        default=REQUESTS_PER_MINUTE,
        help=f"每分钟请求数，默认 {REQUESTS_PER_MINUTE}",
    )
    parser.add_argument(
        "--single",
        action="store_true",
        help="仅运行单次测试请求",
    )
    parser.add_argument(
        "--burst",
        type=int,
        metavar="N",
        default=DEFAULT_BURST_COUNT,
        nargs="?",
        const=DEFAULT_BURST_COUNT,
        help=f"并发模式：一次性发送 N 个请求，等待全部完成（默认 {DEFAULT_BURST_COUNT}）",
    )
    parser.add_argument(
        "--verify",
        action="store_true",
        help="启用 VLM 验证：使用视觉语言模型验证生成的图片是否符合提示词",
    )
    parser.add_argument(
        "--no-burst",
        action="store_true",
        help="禁用 burst 模式，使用持续时间模式",
    )
    
    args = parser.parse_args()
    
    benchmark = NanoBananaProBenchmark(enable_vlm_verify=args.verify)
    
    if args.single:
        print("运行单次测试请求...")
        result = await benchmark.run_single_test()
        if result.success:
            print(f"✅ 请求成功！")
            print(f"   延迟: {result.latency_ms:.0f} ms")
            print(f"   图片URL: {result.image_url}")
            if result.vlm_match_score:
                print(f"   VLM验证: {result.vlm_match_score}")
        else:
            print(f"❌ 请求失败: {result.error_message}")
    elif args.no_burst:
        await benchmark.run_benchmark(
            duration_minutes=args.duration,
            requests_per_minute=args.rpm,
        )
    else:
        # 默认使用 burst 模式
        await benchmark.run_burst(count=args.burst)


if __name__ == "__main__":
    asyncio.run(main())

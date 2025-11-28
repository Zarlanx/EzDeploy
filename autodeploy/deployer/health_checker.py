"""Application health checker."""

import asyncio
import time
from typing import Optional

import aiohttp

from autodeploy.config import config
from autodeploy.exceptions import HealthCheckError


class HealthChecker:
    """Check application health after deployment."""
    
    def __init__(
        self,
        timeout: Optional[int] = None,
        interval: Optional[int] = None,
    ):
        self.timeout = timeout or config.deployment.health_check_timeout
        self.interval = interval or config.deployment.health_check_interval
    
    async def wait_for_healthy(
        self,
        url: str,
        health_path: str = "/",
        expected_status: int = 200
    ) -> bool:
        """
        Wait for application to become healthy.
        
        Args:
            url: Base URL of the application
            health_path: Path to health check endpoint
            expected_status: Expected HTTP status code
            
        Returns:
            True if healthy
            
        Raises:
            HealthCheckError: If timeout reached
        """
        full_url = f"{url.rstrip('/')}/{health_path.lstrip('/')}"
        start_time = time.time()
        
        while time.time() - start_time < self.timeout:
            try:
                is_healthy = await self._check_once(full_url, expected_status)
                if is_healthy:
                    return True
            except Exception:
                pass
            
            await asyncio.sleep(self.interval)
        
        raise HealthCheckError(
            f"Application failed to become healthy within {self.timeout}s",
            details={"url": full_url, "timeout": self.timeout}
        )
    
    async def _check_once(self, url: str, expected_status: int) -> bool:
        """Perform a single health check."""
        timeout = aiohttp.ClientTimeout(total=10)
        
        async with aiohttp.ClientSession(timeout=timeout) as session:
            try:
                async with session.get(url, ssl=False) as response:
                    return response.status == expected_status
            except aiohttp.ClientError:
                return False
    
    async def check_tcp_port(self, host: str, port: int, timeout: int = 5) -> bool:
        """Check if TCP port is open."""
        try:
            _, writer = await asyncio.wait_for(
                asyncio.open_connection(host, port),
                timeout=timeout
            )
            writer.close()
            await writer.wait_closed()
            return True
        except (asyncio.TimeoutError, ConnectionRefusedError, OSError):
            return False
    
    async def wait_for_port(self, host: str, port: int) -> bool:
        """Wait for port to become available."""
        start_time = time.time()
        
        while time.time() - start_time < self.timeout:
            if await self.check_tcp_port(host, port):
                return True
            await asyncio.sleep(self.interval)
        
        raise HealthCheckError(
            f"Port {port} not available within {self.timeout}s",
            details={"host": host, "port": port}
        )
    
    def wait_for_healthy_sync(
        self,
        url: str,
        health_path: str = "/",
        expected_status: int = 200
    ) -> bool:
        """Synchronous wrapper for wait_for_healthy."""
        return asyncio.run(
            self.wait_for_healthy(url, health_path, expected_status)
        )


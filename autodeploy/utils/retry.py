"""Retry logic with exponential backoff."""

import time
import functools
from typing import Type, Tuple, Callable, TypeVar, Any

from autodeploy.utils.logger import logger

T = TypeVar('T')


def retry(
    exceptions: Tuple[Type[Exception], ...] = (Exception,),
    max_attempts: int = 3,
    delay: float = 1.0,
    backoff: float = 2.0,
    max_delay: float = 60.0,
) -> Callable[[Callable[..., T]], Callable[..., T]]:
    """
    Decorator for retrying functions with exponential backoff.
    
    Args:
        exceptions: Tuple of exception types to catch
        max_attempts: Maximum number of retry attempts
        delay: Initial delay between retries (seconds)
        backoff: Multiplier for delay after each retry
        max_delay: Maximum delay between retries
        
    Returns:
        Decorated function
    """
    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        @functools.wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> T:
            attempt = 0
            current_delay = delay
            last_exception = None
            
            while attempt < max_attempts:
                try:
                    return func(*args, **kwargs)
                except exceptions as e:
                    attempt += 1
                    last_exception = e
                    
                    if attempt >= max_attempts:
                        logger.error(
                            f"Function {func.__name__} failed after {max_attempts} attempts",
                            error=str(e),
                            attempts=attempt
                        )
                        raise
                    
                    logger.warning(
                        f"Attempt {attempt} failed for {func.__name__}, retrying in {current_delay:.1f}s",
                        error=str(e)
                    )
                    time.sleep(current_delay)
                    current_delay = min(current_delay * backoff, max_delay)
            
            # Should not reach here, but raise last exception if we do
            if last_exception:
                raise last_exception
            raise RuntimeError("Unexpected state in retry decorator")
        
        return wrapper
    return decorator


async def retry_async(
    func: Callable[..., T],
    exceptions: Tuple[Type[Exception], ...] = (Exception,),
    max_attempts: int = 3,
    delay: float = 1.0,
    backoff: float = 2.0,
    max_delay: float = 60.0,
) -> T:
    """
    Retry an async function with exponential backoff.
    
    Args:
        func: Async function to retry
        exceptions: Tuple of exception types to catch
        max_attempts: Maximum number of retry attempts
        delay: Initial delay between retries (seconds)
        backoff: Multiplier for delay after each retry
        max_delay: Maximum delay between retries
        
    Returns:
        Result of the function
    """
    import asyncio
    
    attempt = 0
    current_delay = delay
    last_exception = None
    
    while attempt < max_attempts:
        try:
            return await func()
        except exceptions as e:
            attempt += 1
            last_exception = e
            
            if attempt >= max_attempts:
                raise
            
            await asyncio.sleep(current_delay)
            current_delay = min(current_delay * backoff, max_delay)
    
    if last_exception:
        raise last_exception
    raise RuntimeError("Unexpected state in retry")


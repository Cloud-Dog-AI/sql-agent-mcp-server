#!/usr/bin/env python3
# Copyright 2026 Cloud-Dog, Viewdeck Engineering Limited
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Structured error handling helpers for retry and fallback paths."""

import time
import traceback
from datetime import datetime
from functools import wraps
from typing import Any, Callable, Dict, Optional

from cloud_dog_logging import AppLogger, get_logger

class ServerErrorHandler:
    """Enhanced error handler with automatic recovery capabilities"""
    
    def __init__(self, logger: Optional[AppLogger] = None):
        self.logger = logger or get_logger(__name__)
        self.error_counts: dict[str, int] = {}
        self.last_errors: dict[str, dict[str, Any]] = {}
        self.max_retries = 3
        self.retry_delays = [1, 5, 15]  # seconds
        
    def catch_and_retry(self, operation_name: str, max_retries: Optional[int] = None):
        """Decorator for catching errors and implementing retry logic"""
        def decorator(func: Callable):
            @wraps(func)
            def wrapper(*args, **kwargs):
                retries = max_retries or self.max_retries
                last_exception = None
                
                for attempt in range(retries + 1):
                    try:
                        return func(*args, **kwargs)
                    except Exception as e:
                        last_exception = e
                        error_key = f"{operation_name}:{type(e).__name__}"
                        
                        # Track error counts
                        self.error_counts[error_key] = self.error_counts.get(error_key, 0) + 1
                        self.last_errors[error_key] = {
                            "timestamp": datetime.now().isoformat(),
                            "error": str(e),
                            "traceback": traceback.format_exc(),
                        }
                        
                        if attempt < retries:
                            delay = self.retry_delays[min(attempt, len(self.retry_delays) - 1)]
                            self.logger.warning(
                                "%s failed (attempt %s/%s): %s",
                                operation_name,
                                attempt + 1,
                                retries + 1,
                                e,
                            )
                            self.logger.info("Retrying %s in %ss", operation_name, delay)
                            time.sleep(delay)
                        else:
                            self.logger.error(
                                "%s failed after %s attempts: %s",
                                operation_name,
                                retries + 1,
                                e,
                            )
                            self.logger.error("Last traceback: %s", traceback.format_exc())
                
                # All retries exhausted, raise the last exception
                raise last_exception
            return wrapper
        return decorator
    
    def catch_and_fallback(self, operation_name: str, fallback_value: Any = None):
        """Decorator for catching errors and providing fallback"""
        def decorator(func: Callable):
            @wraps(func)
            def wrapper(*args, **kwargs):
                try:
                    return func(*args, **kwargs)
                except Exception as e:
                    self.logger.error("%s failed: %s", operation_name, e)
                    self.logger.debug("Traceback: %s", traceback.format_exc())
                    
                    # Track error
                    error_key = f"{operation_name}:{type(e).__name__}"
                    self.error_counts[error_key] = self.error_counts.get(error_key, 0) + 1
                    self.last_errors[error_key] = {
                        "timestamp": datetime.now().isoformat(),
                        "error": str(e),
                        "traceback": traceback.format_exc(),
                    }
                    
                    self.logger.info("Using fallback value for %s", operation_name)
                    return fallback_value
            return wrapper
        return decorator
    
    def log_critical_error(self, operation: str, error: Exception, context: Optional[Dict[str, Any]] = None):
        """Log critical errors with full context"""
        error_data = {
            "timestamp": datetime.now().isoformat(),
            "operation": operation,
            "error_type": type(error).__name__,
            "error_message": str(error),
            "traceback": traceback.format_exc(),
            "context": context or {},
        }
        
        self.logger.critical(
            "Critical error in %s: %s",
            operation,
            error,
            extra={"error_context": error_data},
        )
    
    def get_error_summary(self) -> Dict[str, Any]:
        """Get summary of recent errors"""
        return {
            'error_counts': self.error_counts,
            'last_errors': self.last_errors,
            'total_errors': sum(self.error_counts.values())
        }
    
    def reset_error_counts(self):
        """Reset error tracking"""
        self.error_counts.clear()
        self.last_errors.clear()
        self.logger.info("Error counts reset")

# Global error handler instance
error_handler = ServerErrorHandler()

# Convenience decorators
def catch_and_retry(operation_name: str, max_retries: Optional[int] = None):
    return error_handler.catch_and_retry(operation_name, max_retries)

def catch_and_fallback(operation_name: str, fallback_value: Any = None):
    return error_handler.catch_and_fallback(operation_name, fallback_value)

def safe_llm_call(operation_name: str):
    """Specialized decorator for LLM calls with timeout handling"""
    def decorator(func: Callable):
        @wraps(func)
        def wrapper(*args, **kwargs):
            try:
                # Add timeout to kwargs if not present
                if 'timeout' not in kwargs:
                    kwargs['timeout'] = 240  # Default 4 minutes
                
                return func(*args, **kwargs)
            except TimeoutError as e:
                error_handler.log_critical_error(f"LLM_TIMEOUT_{operation_name}", e, {'timeout': kwargs.get('timeout')})
                raise
            except Exception as e:
                if "timeout" in str(e).lower() or "connection" in str(e).lower():
                    error_handler.log_critical_error(f"LLM_CONNECTION_{operation_name}", e)
                else:
                    error_handler.log_critical_error(f"LLM_ERROR_{operation_name}", e)
                raise
        return wrapper
    return decorator

def safe_database_call(operation_name: str):
    """Specialized decorator for database calls with connection handling"""
    def decorator(func: Callable):
        @wraps(func)
        def wrapper(*args, **kwargs):
            try:
                return func(*args, **kwargs)
            except ConnectionError as e:
                error_handler.log_critical_error(f"DB_CONNECTION_{operation_name}", e)
                raise
            except Exception as e:
                if "connection" in str(e).lower() or "timeout" in str(e).lower():
                    error_handler.log_critical_error(f"DB_ERROR_{operation_name}", e)
                else:
                    error_handler.log_critical_error(f"DB_QUERY_{operation_name}", e)
                raise
        return wrapper
    return decorator

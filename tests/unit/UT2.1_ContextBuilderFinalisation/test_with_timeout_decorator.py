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

"""
Unit tests for the with_timeout decorator
Tests the fixed queue-based timeout mechanism
"""
import unittest
import time
import threading
from src.database.context_builder import with_timeout, TimeoutError
import pytest
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.unit, pytest.mark.db, pytest.mark.fast]



class TestWithTimeoutDecorator(unittest.TestCase):
    """Test the with_timeout decorator with queue-based result handling"""
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")
    
    def test_successful_completion(self):
        """Test that a function completes successfully within timeout"""
        @with_timeout(5)
        def quick_task():
            time.sleep(0.1)
            return "success"
        
        result = quick_task()
        self.assertEqual(result, "success")
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")
    
    def test_timeout_raises_exception(self):
        """Test that a function that exceeds timeout raises TimeoutError"""
        @with_timeout(1)
        def slow_task():
            time.sleep(2)
            return "should not reach here"
        
        with self.assertRaises(TimeoutError):
            slow_task()
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")
    
    def test_exception_propagation(self):
        """Test that exceptions from the function are properly propagated"""
        @with_timeout(5)
        def failing_task():
            raise ValueError("Test error")
        
        with self.assertRaises(ValueError) as context:
            failing_task()
        
        self.assertIn("Test error", str(context.exception))
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")
    
    def test_multiple_calls(self):
        """Test that the decorator works correctly for multiple calls"""
        @with_timeout(2)
        def task(value):
            time.sleep(0.1)
            return value * 2
        
        results = [task(i) for i in range(5)]
        self.assertEqual(results, [0, 2, 4, 6, 8])
    @pytest.mark.UT
    @pytest.mark.mcp
    @pytest.mark.req("FR-096")
    
    def test_result_available_before_timeout(self):
        """Test that result is correctly retrieved even if thread completes quickly"""
        @with_timeout(5)
        def very_quick_task():
            return "fast result"
        
        # This tests the race condition fix - result should be available immediately
        start = time.time()
        result = very_quick_task()
        elapsed = time.time() - start
        
        self.assertEqual(result, "fast result")
        self.assertLess(elapsed, 1.0)  # Should complete quickly, not wait for timeout


if __name__ == '__main__':
    unittest.main()

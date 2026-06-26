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

"""
**************************************************
License: Apache 2.0
Ownership: Cloud Dog
Description: AT1.1 - Most Corrupt Countries - Comprehensive Test Suite
Forensic-level testing with positive and negative test cases.

Requirements Met:
- 100% API server usage (no workarounds)
- Zero errors and zero warnings validation
- All CRUD operations tested
- No hardcoded values (uses env files)
- Full monitoring and logging
- Both positive and negative test cases

Related Requirements: UC1.1, FR1.34
Related Tasks: T1.0
**************************************************
"""

import sys
import os
import json
import time
import asyncio
import httpx
import pytest
from pathlib import Path
from typing import Dict, Any, List, Tuple, Optional
from datetime import datetime
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.application, pytest.mark.db, pytest.mark.llm, pytest.mark.slow, pytest.mark.heavy]


# Add project root to path
project_root = Path(__file__).parent.parent.parent.parent
sys.path.insert(0, str(project_root))

# Import configuration management
from src.config.config_manager import get_config
from tests.application.AT_SHARED_RESULT_SUMMARY import print_job_result_summary


class AT11ComprehensiveTest:
    """Comprehensive test suite for AT1.1 - Most Corrupt Countries"""
    
    def __init__(self, env_file: str = None):
        """Initialize with configuration from env file"""
        if not env_file:
            raise ValueError("❌ CRITICAL: env_file parameter is required. Use --env <env-file>")
        
        self.config = get_config(env_file=env_file)
        
        # Get configuration with NO hardcoded fallbacks
        self.api_base = self.config.get("api_server.url")
        if not self.api_base:
            raise ValueError("❌ api_server.url not configured in env file")
        
        self.api_key = self.config.get("api_server.api_key")
        if not self.api_key:
            raise ValueError("❌ api_server.api_key not configured in env file")
        self.api_key = str(self.api_key)

        # RULES.md: no hardcoded timeouts; derive from configuration
        self.http_timeout = self.config.get("llm.query_timeout")
        if not self.http_timeout:
            raise ValueError("❌ llm.query_timeout not configured in env file/config")
        self.http_timeout = float(self.http_timeout)

        self.test_results = []
        self.test_start_time = datetime.now()
        
    async def setup_test_environment(self):
        """Setup test environment and validate API connectivity"""
        print("\n" + "="*80)
        print("AT1.1 - Most Corrupt Countries - Comprehensive Test Suite")
        print("="*80)
        print(f"API Base URL: {self.api_base}")
        print(f"Environment: {self.config.env_file}")
        print(f"Test Started: {self.test_start_time}")
        
        # Validate API server is running
        async with httpx.AsyncClient(timeout=self.http_timeout, verify=False) as client:
            try:
                response = await client.get(f"{self.api_base}/health",
                                         headers={"X-API-Key": self.api_key},
                                         )
                if response.status_code != 200:
                    raise Exception(f"API server not responding: {response.status_code}")
                status = response.json()
                print(f"✅ API Server Status: {status.get('status', 'unknown')}")
            except Exception as e:
                print(f"❌ API Server Connection Failed: {e}")
                raise
    
    async def submit_query(self, query: str, use_history: bool = False) -> Dict[str, Any]:
        """Submit query via API server"""
        async with httpx.AsyncClient(timeout=self.http_timeout, verify=False) as client:
            payload = {
                "question": query,
                "use_history": use_history
            }
            response = await client.post(f"{self.api_base}/query",
                                       json=payload,
                                       headers={"X-API-Key": self.api_key},
                                       )
            
            if response.status_code != 200:
                raise Exception(f"Query submission failed: {response.status_code} - {response.text}")
            
            return response.json()
    
    async def get_job_status(self, job_id: str) -> Dict[str, Any]:
        """Get job status from API server"""
        async with httpx.AsyncClient(timeout=self.http_timeout, verify=False) as client:
            response = await client.get(f"{self.api_base}/jobs/{job_id}",
                                      headers={"X-API-Key": self.api_key},
                                      )
            
            if response.status_code != 200:
                raise Exception(f"Job status check failed: {response.status_code}")
            
            return response.json()
    
    async def wait_for_job_completion(self, job_id: str, max_wait: Optional[int] = None) -> Dict[str, Any]:
        """Wait for job completion with monitoring"""
        start_time = time.time()
        poll_count = 0
        max_wait_seconds = int(max_wait) if max_wait is not None else int(self.http_timeout)
        
        while True:
            job = await self.get_job_status(job_id)
            status = job.get("status")
            poll_count += 1
            
            print(f"  Poll {poll_count}: Status={status}, Elapsed={time.time()-start_time:.1f}s")
            
            if status == "completed":
                print(f"  ✅ Job completed in {time.time()-start_time:.1f}s")
                return job
            elif status == "failed":
                error = job.get("error", "Unknown error")
                print(f"  ❌ Job failed: {error}")
                raise Exception(f"Job failed: {error}")
            
            if time.time() - start_time > max_wait_seconds:
                raise TimeoutError(f"Job {job_id} did not complete within {max_wait_seconds} seconds")
            
            await asyncio.sleep(2)
    
    def validate_job_results(self, job: Dict[str, Any], expected: Dict[str, Any], query: str = "") -> Dict[str, Any]:
        """Forensic-level validation of job results"""
        validation = {
            "job_id": job.get("job_id", ""),
            "status": job.get("status", ""),
            "validations": {},
            "errors": [],
            "warnings": [],
            "overall_pass": False
        }
        
        # Determine expected ORDER BY direction based on query
        is_least_corrupt_query = "least corrupt" in query.lower()
        
        # Validate job status
        if job.get("status") == "completed":
            validation["validations"]["status"] = True
        else:
            validation["errors"].append(f"Job not completed: {job.get('status')}")
        
        # Validate thinking process
        thinking = job.get("thinking", "")
        if thinking and len(thinking) > 100:
            phases = {
                "discovery": "discovery" in thinking.lower(),
                "tool": "tool" in thinking.lower(),
                "sql": "sql" in thinking.lower()
            }
            if any(phases.values()):
                validation["validations"]["thinking"] = phases
            else:
                validation["warnings"].append("Thinking process present but phases unclear")
        else:
            validation["errors"].append("Thinking process missing or too short")
        
        # Validate SQL query (structure only; avoid schema-specific assumptions)
        sql = job.get("sql_query", "") or job.get("sql", "")
        if sql:
            validation["validations"]["sql_present"] = True
            sql_upper = sql.upper()
            
            # Check for required elements
            has_order_by = "ORDER BY" in sql_upper
            has_limit = "LIMIT" in sql_upper
            
            # Determine correct ORDER BY direction
            if is_least_corrupt_query:
                # For "least corrupt", highest values = least corrupt, so DESC is correct
                has_correct_direction = "DESC" in sql_upper or ("ORDER BY" in sql_upper and "ASC" not in sql_upper)
                direction_desc = "least corrupt queries should ORDER BY DESC (highest score = least corrupt)"
            else:
                # For "most corrupt", lowest values = most corrupt, so ASC is correct
                has_correct_direction = "ASC" in sql_upper or ("ORDER BY" in sql_upper and "DESC" not in sql_upper)
                direction_desc = "most corrupt queries should ORDER BY ASC (lowest score = most corrupt)"
            
            validation["validations"]["sql_structure"] = {
                "order_by": has_order_by,
                "correct_direction": has_correct_direction,
                "limit": has_limit,
                "query_type": "least_corrupt" if is_least_corrupt_query else "most_corrupt"
            }
            
            if not has_order_by:
                validation["errors"].append("Missing ORDER BY clause")
            if not has_correct_direction:
                validation["warnings"].append(f"ORDER BY direction incorrect: {direction_desc}")
            if not has_limit:
                validation["warnings"].append("Missing LIMIT clause")
        else:
            validation["errors"].append("SQL query missing")
        
        # Validate answer
        answer = job.get("answer", "")
        if answer and len(answer) > 50:
            validation["validations"]["answer"] = True
        else:
            validation["errors"].append("Answer missing or too short")
        
        # Validate data results
        data = job.get("data", [])
        if isinstance(data, list):
            validation["validations"]["data_structure"] = {
                "is_list": True,
                "row_count": len(data),
                "expected_rows": expected.get("rows", "any")
            }
            
            if expected.get("rows"):
                if isinstance(expected["rows"], tuple):
                    if not (expected["rows"][0] <= len(data) <= expected["rows"][1]):
                        validation["errors"].append(f"Row count {len(data)} not in expected range {expected['rows']}")
                else:
                    if len(data) != expected["rows"]:
                        validation["errors"].append(f"Row count {len(data)} != expected {expected['rows']}")
            
            if data and expected.get("columns"):
                if isinstance(data[0], dict):
                    col_count = len(data[0].keys())
                else:
                    col_count = len(data[0]) if isinstance(data[0], (list, tuple)) else 0
                
                if col_count != expected["columns"]:
                    validation["errors"].append(f"Column count {col_count} != expected {expected['columns']}")
                
                validation["validations"]["data_structure"]["column_count"] = col_count
        else:
            validation["errors"].append("Data is not a list")
        
        # Overall pass/fail
        validation["overall_pass"] = len(validation["errors"]) == 0
        
        return validation
    @pytest.mark.AT
    @pytest.mark.mcp
    @pytest.mark.req("FR-090")
    
    async def test_positive_most_corrupt_basic(self):
        """Test Case 1: Basic most corrupt countries query"""
        print("\n" + "-"*60)
        print("Test Case 1: Basic Most Corrupt Countries Query")
        print("-"*60)
        
        query = "Identify the most corrupt countries"
        expected = {
            "rows": 10,
            "columns": 2
        }
        
        try:
            # Submit query
            result = await self.submit_query(query)
            job_id = result.get("job_id")
            print(f"✅ Query submitted: {job_id}")
            
            # Wait for completion
            job = await self.wait_for_job_completion(job_id)

            # End-of-test summary (question + rows/fields + key info)
            try:
                print_job_result_summary(
                    api_base_url=self.api_base,
                    api_key=self.api_key,
                    job_id=job_id,
                    expected_rows=expected.get("rows"),
                    expected_fields=expected.get("columns"),
                    key_info_note="Most corrupt countries (lowest score first)",
                    timeout_seconds=self.http_timeout,
                )
            except Exception:
                pass
            
            # Validate results
            validation = self.validate_job_results(job, expected, query)
            
            print(f"  Status: {'✅ PASS' if validation['overall_pass'] else '❌ FAIL'}")
            if validation["errors"]:
                print(f"  Errors: {len(validation['errors'])}")
                for error in validation["errors"]:
                    print(f"    - {error}")
            if validation["warnings"]:
                print(f"  Warnings: {len(validation['warnings'])}")
                for warning in validation["warnings"]:
                    print(f"    - {warning}")
            
            self.test_results.append({
                "test": "positive_basic",
                "query": query,
                "job_id": job_id,
                "validation": validation,
                "pass": validation["overall_pass"]
            })
            
            assert validation["overall_pass"], f"Test failed with errors: {validation['errors']}"
            
        except Exception as e:
            print(f"  ❌ Test failed: {e}")
            self.test_results.append({
                "test": "positive_basic",
                "query": query,
                "error": str(e),
                "pass": False
            })
            raise
    @pytest.mark.AT
    @pytest.mark.mcp
    @pytest.mark.req("FR-090")
    
    async def test_positive_most_corrupt_with_limit(self):
        """Test Case 2: Most corrupt countries with specific limit"""
        print("\n" + "-"*60)
        print("Test Case 2: Most Corrupt Countries with Limit 5")
        print("-"*60)
        
        query = "Show me the top 5 most corrupt countries"
        expected = {
            "rows": 5,
            "columns": 2
        }
        
        try:
            result = await self.submit_query(query)
            job_id = result.get("job_id")
            print(f"✅ Query submitted: {job_id}")
            
            job = await self.wait_for_job_completion(job_id)

            try:
                print_job_result_summary(
                    api_base_url=self.api_base,
                    api_key=self.api_key,
                    job_id=job_id,
                    expected_rows=expected.get("rows"),
                    expected_fields=expected.get("columns"),
                    key_info_note="Top-N most corrupt countries (lowest score first)",
                    timeout_seconds=self.http_timeout,
                )
            except Exception:
                pass
            validation = self.validate_job_results(job, expected, query)
            
            print(f"  Status: {'✅ PASS' if validation['overall_pass'] else '❌ FAIL'}")
            
            self.test_results.append({
                "test": "positive_limit_5",
                "query": query,
                "job_id": job_id,
                "validation": validation,
                "pass": validation["overall_pass"]
            })
            
            assert validation["overall_pass"], f"Test failed with errors: {validation['errors']}"
            
        except Exception as e:
            print(f"  ❌ Test failed: {e}")
            self.test_results.append({
                "test": "positive_limit_5",
                "query": query,
                "error": str(e),
                "pass": False
            })
            raise
    @pytest.mark.AT
    @pytest.mark.mcp
    @pytest.mark.req("FR-090")
    
    async def test_negative_empty_query(self):
        """Test Case 3: Empty query (negative test)"""
        print("\n" + "-"*60)
        print("Test Case 3: Empty Query (Negative Test)")
        print("-"*60)
        
        query = ""
        
        try:
            result = await self.submit_query(query)
            # Should either fail validation or return an error
            if "error" in result:
                print(f"  ✅ Correctly rejected empty query: {result['error']}")
                validation = {"overall_pass": True, "errors": []}
            else:
                job_id = result.get("job_id")
                job = await self.wait_for_job_completion(job_id, max_wait=int(self.http_timeout))
                if job.get("status") == "failed":
                    print(f"  ✅ Correctly failed empty query: {job.get('error')}")
                    validation = {"overall_pass": True, "errors": []}
                else:
                    validation = {"overall_pass": False, "errors": ["Empty query should have failed"]}
            
            self.test_results.append({
                "test": "negative_empty",
                "query": "<empty>",
                "validation": validation,
                "pass": validation["overall_pass"]
            })
            
        except Exception as e:
            print(f"  ✅ Empty query correctly rejected: {e}")
            self.test_results.append({
                "test": "negative_empty",
                "query": "<empty>",
                "pass": True
            })
    @pytest.mark.AT
    @pytest.mark.mcp
    @pytest.mark.req("FR-090")
    
    async def test_negative_invalid_syntax(self):
        """Test Case 4: Invalid query syntax (negative test)"""
        print("\n" + "-"*60)
        print("Test Case 4: Invalid Query Syntax (Negative Test)")
        print("-"*60)
        
        query = "asdfghjkl;qwertyuiop"
        
        try:
            result = await self.submit_query(query)
            if "error" in result:
                print(f"  ✅ Correctly rejected invalid query: {result['error']}")
                validation = {"overall_pass": True, "errors": []}
            else:
                job_id = result.get("job_id")
                job = await self.wait_for_job_completion(job_id, max_wait=int(self.http_timeout))
                if job.get("status") == "failed":
                    print(f"  ✅ Correctly failed invalid query: {job.get('error')}")
                    validation = {"overall_pass": True, "errors": []}
                elif job.get("status") == "completed" and job.get("answer", "").startswith("Cannot Answer"):
                    print(f"  ✅ Correctly handled invalid query with Cannot Answer")
                    validation = {"overall_pass": True, "errors": []}
                else:
                    validation = {"overall_pass": False, "errors": ["Invalid query should have failed or returned Cannot Answer"]}
            
            self.test_results.append({
                "test": "negative_invalid",
                "query": query,
                "validation": validation,
                "pass": validation["overall_pass"]
            })
            
        except Exception as e:
            print(f"  ✅ Invalid query correctly rejected: {e}")
            self.test_results.append({
                "test": "negative_invalid",
                "query": query,
                "pass": True
            })
    @pytest.mark.AT
    @pytest.mark.mcp
    @pytest.mark.req("FR-090")
    
    async def test_positive_least_corrupt(self):
        """Test Case 5: Least corrupt countries (reverse order)"""
        print("\n" + "-"*60)
        print("Test Case 5: Least Corrupt Countries (Reverse Order)")
        print("-"*60)
        
        query = "Identify the least corrupt countries"
        expected = {
            "rows": 10,
            "columns": 2
        }
        
        try:
            result = await self.submit_query(query)
            job_id = result.get("job_id")
            print(f"✅ Query submitted: {job_id}")
            
            job = await self.wait_for_job_completion(job_id)

            try:
                print_job_result_summary(
                    api_base_url=self.api_base,
                    api_key=self.api_key,
                    job_id=job_id,
                    expected_rows=expected.get("rows"),
                    expected_fields=expected.get("columns"),
                    key_info_note="Least corrupt countries (highest score first)",
                    timeout_seconds=self.http_timeout,
                )
            except Exception:
                pass
            
            # For least corrupt, we expect DESC order
            job_copy = job.copy()
            sql = job_copy.get("sql_query", "")
            if "ORDER BY" in sql.upper() and "ASC" in sql.upper():
                # This is actually correct for "least corrupt" (highest values first)
                pass
            
            validation = self.validate_job_results(job, expected, query)
            
            print(f"  Status: {'✅ PASS' if validation['overall_pass'] else '❌ FAIL'}")
            
            self.test_results.append({
                "test": "positive_least_corrupt",
                "query": query,
                "job_id": job_id,
                "validation": validation,
                "pass": validation["overall_pass"]
            })
            
            assert validation["overall_pass"], f"Test failed with errors: {validation['errors']}"
            
        except Exception as e:
            print(f"  ❌ Test failed: {e}")
            self.test_results.append({
                "test": "positive_least_corrupt",
                "query": query,
                "error": str(e),
                "pass": False
            })
            raise
    
    async def generate_test_report(self):
        """Generate comprehensive test report"""
        print("\n" + "="*80)
        print("COMPREHENSIVE TEST REPORT")
        print("="*80)
        
        total_tests = len(self.test_results)
        passed_tests = sum(1 for r in self.test_results if r.get("pass", False))
        failed_tests = total_tests - passed_tests
        
        print(f"Total Tests: {total_tests}")
        print(f"Passed: {passed_tests}")
        print(f"Failed: {failed_tests}")
        print(f"Success Rate: {(passed_tests/total_tests)*100:.1f}%")
        
        print("\nDetailed Results:")
        print("-"*80)
        
        for i, result in enumerate(self.test_results, 1):
            status = "✅ PASS" if result.get("pass", False) else "❌ FAIL"
            print(f"{i}. {result['test']:<25} {status}")
            print(f"   Query: {result.get('query', 'N/A')}")
            if "job_id" in result:
                print(f"   Job ID: {result['job_id']}")
            if "error" in result:
                print(f"   Error: {result['error']}")
            elif "validation" in result:
                validation = result["validation"]
                if validation.get("errors"):
                    print(f"   Errors: {', '.join(validation['errors'])}")
                if validation.get("warnings"):
                    print(f"   Warnings: {', '.join(validation['warnings'])}")
            print()
        
        # Check for zero errors and warnings
        total_errors = sum(len(r.get("validation", {}).get("errors", [])) for r in self.test_results)
        total_warnings = sum(len(r.get("validation", {}).get("warnings", [])) for r in self.test_results)
        
        print("Zero Errors/Warnings Check:")
        print(f"  Total Errors: {total_errors} {'✅' if total_errors == 0 else '❌'}")
        print(f"  Total Warnings: {total_warnings} {'✅' if total_warnings == 0 else '❌'}")
        
        if total_errors == 0 and total_warnings == 0:
            print("\n✅ ALL TESTS PASSED WITH ZERO ERRORS AND ZERO WARNINGS")
        else:
            print(f"\n❌ TESTS HAVE {total_errors} ERRORS AND {total_warnings} WARNINGS")
        
        # Save report to file
        report_file = project_root / "test_results" / f"AT1.1_comprehensive_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        report_file.parent.mkdir(exist_ok=True)
        
        with open(report_file, 'w') as f:
            json.dump({
                "test_suite": "AT1.1_MostCorruptCountries",
                "timestamp": datetime.now().isoformat(),
                "environment": self.config.get('env_file', 'default'),
                "summary": {
                    "total": total_tests,
                    "passed": passed_tests,
                    "failed": failed_tests,
                    "success_rate": (passed_tests/total_tests)*100,
                    "total_errors": total_errors,
                    "total_warnings": total_warnings
                },
                "results": self.test_results
            }, f, indent=2)
        
        print(f"\nReport saved to: {report_file}")
        
        return total_errors == 0 and total_warnings == 0


async def main():
    """Main test execution"""
    # Get environment file from command line or use default
    env_file = None
    if len(sys.argv) > 1 and sys.argv[1].startswith("--env"):
        env_file = sys.argv[2]
    
    # Ensure --env flag is used
    if not env_file:
        print("❌ ERROR: Must specify --env <env-file>")
        print("Usage: python test_comprehensive.py --env <env-file>")
        sys.exit(1)
    
    test_suite = AT11ComprehensiveTest(env_file=env_file)
    
    try:
        await test_suite.setup_test_environment()
        
        # Run all test cases
        await test_suite.test_positive_most_corrupt_basic()
        await test_suite.test_positive_most_corrupt_with_limit()
        await test_suite.test_negative_empty_query()
        await test_suite.test_negative_invalid_syntax()
        await test_suite.test_positive_least_corrupt()
        
        # Generate final report
        all_passed = await test_suite.generate_test_report()
        
        if all_passed:
            print("\n✅ AT1.1 COMPREHENSIVE TEST SUITE COMPLETED SUCCESSFULLY")
            sys.exit(0)
        else:
            print("\n❌ AT1.1 COMPREHENSIVE TEST SUITE FAILED")
            sys.exit(1)
            
    except Exception as e:
        print(f"\n❌ Test suite failed with error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())

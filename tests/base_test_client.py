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
Base test client for sequential testing across API, MCP, A2A, and WEB interfaces
"""

import os
import requests
import json
import asyncio
import websockets
import httpx
from typing import Dict, Any, Optional, List
from enum import Enum


class Interface(Enum):
    """Test interface types"""
    API = "api"
    MCP = "mcp"
    A2A = "a2a"
    WEB = "web"


class BaseTestClient:
    """Base class for sequential interface testing"""
    
    def __init__(self, api_url: str | None = None, 
                 mcp_url: str | None = None,
                 a2a_url: str | None = None,
                 web_url: str | None = None,
                 api_key: str | None = None,
                 test_mode: str = "json"):
        """
        Initialize base test client
        
        Args:
            api_url: API server URL
            mcp_url: MCP server URL
            a2a_url: A2A server WebSocket URL
            web_url: Web server URL
            api_key: API key for authentication
            test_mode: Test execution mode ("json" or "default")
        """
        api_port = os.getenv("CLOUD_DOG__API_SERVER__PORT", "8040")
        mcp_port = os.getenv("CLOUD_DOG__MCP_SERVER__PORT", "8042")
        a2a_port = os.getenv("CLOUD_DOG__A2A_SERVER__PORT", "8043")
        web_port = os.getenv("CLOUD_DOG__WEB_SERVER__PORT", "8041")

        self.api_url = api_url or os.getenv("CLOUD_DOG__API_SERVER__URL", f"http://localhost:{api_port}")
        self.mcp_url = mcp_url or os.getenv("CLOUD_DOG__MCP_SERVER__URL", f"http://localhost:{mcp_port}")
        self.a2a_url = a2a_url or os.getenv("CLOUD_DOG__A2A_SERVER__URL", f"ws://localhost:{a2a_port}")
        self.web_url = web_url or os.getenv("CLOUD_DOG__WEB_SERVER__URL", f"http://localhost:{web_port}")
        self.api_key = api_key or os.getenv("CLOUD_DOG__API_SERVER__API_KEY", "12345678")
        self.test_mode = test_mode
        self.session = requests.Session()
        self.session.headers.update({"X-API-Key": self.api_key})
    
    def query_api(self, question: str, use_json_mode: bool = None) -> Optional[Dict[str, Any]]:
        """
        Query via REST API
        
        Args:
            question: Natural language question
            use_json_mode: Use JSON-structured flow (None = use test_mode default)
            
        Returns:
            Response JSON or None if failed
        """
        use_json = use_json_mode if use_json_mode is not None else (self.test_mode == "json")
        
        try:
            endpoint = "/query_json_structured" if use_json else "/query"
            response = self.session.post(
                f"{self.api_url}{endpoint}",
                json={"question": question, "use_history": False},
                timeout=600
            )
            
            if response.status_code == 200:
                return response.json()
            else:
                print(f"  ✗ API error: {response.status_code} - {response.text}")
                return None
                
        except Exception as e:
            print(f"  ✗ API connection error: {e}")
            return None
    
    async def query_mcp(self, question: str) -> Optional[Dict[str, Any]]:
        """
        Query via MCP protocol
        
        Args:
            question: Natural language question
            
        Returns:
            Response JSON or None if failed
        """
        # TODO: Implement MCP client
        print(f"  ⚠ MCP testing not yet implemented")
        return None
    
    async def query_a2a(self, question: str) -> Optional[Dict[str, Any]]:
        """
        Query via A2A WebSocket
        
        Args:
            question: Natural language question
            
        Returns:
            Response JSON or None if failed
        """
        try:
            async with websockets.connect(self.a2a_url) as websocket:
                query_msg = {
                    "action": "query",
                    "question": question,
                    "use_history": False,
                    "wait": True
                }
                
                await websocket.send(json.dumps(query_msg))
                response = await websocket.recv()
                result = json.loads(response)
                
                if result.get('status') == 'success':
                    return result
                else:
                    print(f"  ✗ A2A error: {result.get('error')}")
                    return None
                    
        except Exception as e:
            print(f"  ✗ A2A connection error: {e}")
            return None
    
    def query_web(self, question: str) -> Optional[Dict[str, Any]]:
        """
        Query via Web UI (proxy to API)
        
        Args:
            question: Natural language question
            
        Returns:
            Response JSON or None if failed
        """
        # Web UI typically proxies to API, so use API client
        return self.query_api(question)
    
    def validate_result(self, result: Dict[str, Any], expected: Dict[str, Any]) -> bool:
        """
        Validate result against expected outcome
        
        Args:
            result: Actual result from query
            expected: Expected outcome specification
            
        Returns:
            True if result matches expected, False otherwise
        """
        # TODO: Implement LLM-based validation
        # For now, basic structure validation
        if not result or result.get('status') != 'success':
            return False
        
        data = result.get('result', [])
        if not isinstance(data, list):
            return False
        
        # Check row count
        if 'rows' in expected:
            if len(data) != expected['rows']:
                print(f"  ✗ Row count mismatch: expected {expected['rows']}, got {len(data)}")
                return False
        
        # Check column count
        if 'columns' in expected and data:
            if len(data[0].keys()) != expected['columns']:
                print(f"  ✗ Column count mismatch: expected {expected['columns']}, got {len(data[0].keys())}")
                return False
        
        return True
    
    async def run_sequential_test(self, question: str, expected: Dict[str, Any], 
                                 interfaces: List[Interface] = None) -> Dict[str, bool]:
        """
        Run test sequentially across specified interfaces
        
        Args:
            question: Test query/question
            expected: Expected outcome specification
            interfaces: List of interfaces to test (default: all)
            
        Returns:
            Dictionary mapping interface to pass/fail status
        """
        if interfaces is None:
            interfaces = [Interface.API, Interface.MCP, Interface.A2A, Interface.WEB]
        
        results = {}
        
        for interface in interfaces:
            print(f"\n{'='*80}")
            print(f"Testing {interface.value.upper()}: {question[:60]}...")
            print(f"{'='*80}")
            
            if interface == Interface.API:
                result = self.query_api(question)
                results[interface] = self.validate_result(result, expected) if result else False
                
            elif interface == Interface.MCP:
                result = await self.query_mcp(question)
                results[interface] = self.validate_result(result, expected) if result else False
                
            elif interface == Interface.A2A:
                result = await self.query_a2a(question)
                results[interface] = self.validate_result(result, expected) if result else False
                
            elif interface == Interface.WEB:
                result = self.query_web(question)
                results[interface] = self.validate_result(result, expected) if result else False
            
            if results[interface]:
                print(f"  ✅ {interface.value.upper()} test PASSED")
            else:
                print(f"  ❌ {interface.value.upper()} test FAILED")
                # Stop on first failure (sequential testing)
                break
        
        return results

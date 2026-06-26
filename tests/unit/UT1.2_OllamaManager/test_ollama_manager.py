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
Test script for OllamaManager functionality
Demonstrates model checking, listing, and loading
"""
import sys
import os
import logging
import pytest
from pathlib import Path
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.unit, pytest.mark.llm, pytest.mark.fast]


# Setup paths - go up to project root
project_root = Path(__file__).parent.parent.parent.parent
sys.path.insert(0, str(project_root))

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Import the OllamaManager
from src.llm.ollama_manager import OllamaManager
# This module is an interactive/manual smoke script, not an automated unit test suite.
pytestmark = pytest.mark.skip(reason="Manual Ollama smoke workflow; excluded from automated UT runs")


def print_header(text):
    """Print a formatted header"""
    print("\n" + "="*70)
    print(f"  {text}")
    print("="*70)
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_connection():
    """Test 1: Check Ollama server connection"""
    print_header("TEST 1: Ollama Server Connection")
    
    manager = OllamaManager(
        base_url="https://llm.example.com",
        logger=logger
    )
    
    if manager.check_connection():
        print("✅ Ollama server is accessible")
        return True
    else:
        print("❌ Cannot reach Ollama server - is it running?")
        return False
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_list_models():
    """Test 2: List available models"""
    print_header("TEST 2: List Available Models")
    
    manager = OllamaManager(
        base_url="https://llm.example.com",
        logger=logger
    )
    
    models = manager.list_models()
    
    if models:
        print(f"✅ Found {len(models)} model(s):")
        for model in models:
            print(f"   - {model}")
        return True
    else:
        print("⚠️  No models currently loaded in Ollama")
        return False
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_check_model(model_name: str):
    """Test 3: Check if specific model exists"""
    print_header(f"TEST 3: Check Model Availability - '{model_name}'")
    
    manager = OllamaManager(
        base_url="https://llm.example.com",
        logger=logger
    )
    
    if manager.model_exists(model_name):
        print(f"✅ Model '{model_name}' is available")
        return True
    else:
        print(f"❌ Model '{model_name}' is NOT available")
        return False
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_ensure_model_loaded(model_name: str, auto_pull: bool = True):
    """Test 4: Ensure model is loaded (pull if necessary)"""
    print_header(f"TEST 4: Ensure Model Loaded - '{model_name}'")
    
    manager = OllamaManager(
        base_url="https://llm.example.com",
        logger=logger
    )
    
    if manager.ensure_model_loaded(model_name, auto_pull=auto_pull, max_wait=300):
        print(f"✅ Model '{model_name}' is now available")
        return True
    else:
        print(f"❌ Failed to ensure model '{model_name}' is loaded")
        return False
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_model_info(model_name: str):
    """Test 5: Get model information"""
    print_header(f"TEST 5: Model Information - '{model_name}'")
    
    manager = OllamaManager(
        base_url="https://llm.example.com",
        logger=logger
    )
    
    info = manager.show_model_info(model_name)
    
    if info:
        print(f"✅ Retrieved model information")
        return True
    else:
        print(f"⚠️  Could not fetch model information")
        return False
@pytest.mark.UT
@pytest.mark.mcp
@pytest.mark.req("FR-096")


def test_inference(model_name: str):
    """Test 6: Test model inference"""
    print_header(f"TEST 6: Test Inference - '{model_name}'")
    
    manager = OllamaManager(
        base_url="https://llm.example.com",
        logger=logger
    )
    
    if manager.test_model_inference(model_name, test_prompt="Say 'OK'", timeout=120):
        print(f"✅ Model inference successful")
        return True
    else:
        print(f"❌ Model inference failed")
        return False


def main():
    """Run all tests"""
    print("\n" + "#"*70)
    print("# OllamaManager Test Suite")
    print("#"*70)
    
    results = {}
    
    # Test 1: Connection
    results['connection'] = test_connection()
    
    if not results['connection']:
        print("\n⚠️  Ollama server is not reachable. Cannot continue with other tests.")
        return results
    
    # Test 2: List models
    results['list_models'] = test_list_models()
    
    # Test 3: Check for qwen3:14b
    model_to_test = "qwen3:14b"
    results['check_model'] = test_check_model(model_to_test)
    
    # Test 4: Ensure model is loaded (this will pull if needed)
    print_header("IMPORTANT: Next step will attempt to pull the model if not available")
    print("This can take 10-20 minutes depending on model size and network speed")
    user_input = input("Continue with model loading? (yes/no): ").strip().lower()
    
    if user_input == 'yes':
        results['ensure_model'] = test_ensure_model_loaded(model_to_test, auto_pull=True)
        
        if results['ensure_model']:
            # Test 5: Get model info
            results['model_info'] = test_model_info(model_to_test)
            
            # Test 6: Test inference
            results['inference'] = test_inference(model_to_test)
    else:
        print("⏭️  Skipping model loading tests")
        results['ensure_model'] = None
        results['model_info'] = None
        results['inference'] = None
    
    # Summary
    print_header("TEST SUMMARY")
    
    for test_name, result in results.items():
        if result is True:
            status = "✅ PASSED"
        elif result is False:
            status = "❌ FAILED"
        else:
            status = "⏭️  SKIPPED"
        
        print(f"  {test_name:20} {status}")
    
    print("\n" + "#"*70)
    
    return results


if __name__ == '__main__':
    main()

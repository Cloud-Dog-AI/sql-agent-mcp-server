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
Simple Ollama Inference Test
Connects to Ollama and runs a short inference request
Waits up to 240 seconds for response with detailed logging
"""
import sys
import os
import logging
import argparse
import time
import requests
from pathlib import Path
from datetime import datetime
import pytest
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.unit, pytest.mark.llm, pytest.mark.fast]



# Setup paths
project_root = Path(__file__).parent.parent.parent.parent
sys.path.insert(0, str(project_root))

# Configure logging with detailed format
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s | %(levelname)-8s | %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)


def run_inference(base_url: str, model: str, prompt: str, timeout: int = 240) -> bool:
    """
    Run a simple inference request against Ollama
    
    Args:
        base_url: Ollama server base URL
        model: Model name
        prompt: Prompt to send
        timeout: Maximum wait time in seconds
    
    Returns:
        True if successful, False otherwise
    """
    
    logger.info("="*70)
    logger.info("OLLAMA INFERENCE TEST")
    logger.info("="*70)
    
    # Log configuration
    logger.info(f"\nConfiguration:")
    logger.info(f"  Base URL:  {base_url}")
    logger.info(f"  Model:     {model}")
    logger.info(f"  Timeout:   {timeout} seconds")
    logger.info(f"  Prompt:    {prompt}")
    
    # Prepare request
    logger.info(f"\nStep 1: Preparing request...")
    endpoint = f"{base_url}/api/generate"
    payload = {
        'model': model,
        'prompt': prompt,
        'stream': False
    }
    logger.debug(f"  Endpoint: {endpoint}")
    logger.debug(f"  Payload: {payload}")
    
    # Start timer
    start_time = time.time()
    logger.info(f"\nStep 2: Sending request to Ollama...")
    logger.info(f"  Start time: {datetime.now().strftime('%H:%M:%S')}")
    
    try:
        # Make request with timeout
        logger.info(f"  ⏳ Waiting for response (max {timeout}s)...")
        
        response = requests.post(
            endpoint,
            json=payload,
            verify=False,  # SSL verification disabled for self-signed certs
            timeout=timeout
        )
        
        elapsed = time.time() - start_time
        response.raise_for_status()
        
        logger.info(f"\nStep 3: Response received!")
        logger.info(f"  Elapsed time: {elapsed:.1f} seconds")
        logger.info(f"  HTTP status:  {response.status_code}")
        
        # Parse response
        logger.info(f"\nStep 4: Parsing response...")
        result = response.json()
        
        if 'response' in result:
            answer = result['response']
            logger.info(f"  ✅ Response content:")
            
            # Log response in chunks
            for i, line in enumerate(answer.split('\n'), 1):
                if line.strip():
                    logger.info(f"     {line}")
            
            # Additional metrics
            logger.info(f"\nStep 5: Response metrics:")
            logger.info(f"  Content length: {len(answer)} characters")
            logger.info(f"  Lines: {len(answer.split(chr(10)))}")
            
            if 'eval_count' in result:
                logger.info(f"  Tokens generated: {result['eval_count']}")
            if 'eval_duration' in result:
                eval_secs = result['eval_duration'] / 1e9  # Convert nanoseconds to seconds
                logger.info(f"  Generation time: {eval_secs:.1f}s")
            
            logger.info(f"\n✅ INFERENCE SUCCESSFUL")
            logger.info(f"  Total elapsed: {elapsed:.1f} seconds")
            logger.info("="*70)
            
            return True
        else:
            logger.error(f"❌ No response field in result")
            logger.debug(f"  Result: {result}")
            return False
            
    except requests.exceptions.Timeout:
        elapsed = time.time() - start_time
        logger.error(f"\n❌ REQUEST TIMEOUT")
        logger.error(f"  Waited {elapsed:.1f} seconds (max: {timeout}s)")
        logger.error(f"  The Ollama server did not respond within the timeout period")
        logger.info("="*70)
        return False
        
    except requests.exceptions.ConnectionError as e:
        elapsed = time.time() - start_time
        logger.error(f"\n❌ CONNECTION ERROR")
        logger.error(f"  After {elapsed:.1f} seconds: {e}")
        logger.error(f"  Cannot reach Ollama server at {base_url}")
        logger.info("="*70)
        return False
        
    except requests.exceptions.RequestException as e:
        elapsed = time.time() - start_time
        logger.error(f"\n❌ REQUEST ERROR")
        logger.error(f"  After {elapsed:.1f} seconds: {e}")
        logger.info("="*70)
        return False
        
    except Exception as e:
        elapsed = time.time() - start_time
        logger.error(f"\n❌ UNEXPECTED ERROR")
        logger.error(f"  After {elapsed:.1f} seconds: {e}")
        import traceback
        logger.debug(traceback.format_exc())
        logger.info("="*70)
        return False


def main():
    """Main function"""
    
    parser = argparse.ArgumentParser(
        description='Simple Ollama Inference Test - Runs a short request and waits for response',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Test with default settings (qwen3:14b)
  python3 tests/test_ollama_inference.py
  
  # Test with custom model
  python3 tests/test_ollama_inference.py --model granite4:tiny-h
  
  # Test with custom prompt
  python3 tests/test_ollama_inference.py --prompt "Tell me a joke"
  
  # Test with custom Ollama URL
  python3 tests/test_ollama_inference.py --base-url http://localhost:11434
  
  # Verbose logging
  python3 tests/test_ollama_inference.py --verbose
        """
    )
    
    parser.add_argument(
        '--base-url',
        default=os.getenv('OLLAMA_BASE_URL', 'https://llm.example.com'),
        help='Ollama server base URL (default: %(default)s, env: OLLAMA_BASE_URL)'
    )
    
    parser.add_argument(
        '--model',
        default=os.getenv('OLLAMA_MODEL', 'qwen3:14b'),
        help='Model to use (default: %(default)s, env: OLLAMA_MODEL)'
    )
    
    parser.add_argument(
        '--prompt',
        default='Say "Hello, World!" in one sentence.',
        help='Prompt to send (default: "Say Hello, World! in one sentence.")'
    )
    
    parser.add_argument(
        '--timeout',
        type=int,
        default=240,
        help='Maximum wait time in seconds (default: %(default)s)'
    )
    
    parser.add_argument(
        '--verbose',
        action='store_true',
        help='Enable verbose logging (DEBUG level)'
    )
    
    args = parser.parse_args()
    
    # Set logging level
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)
    
    # Run inference
    success = run_inference(
        base_url=args.base_url,
        model=args.model,
        prompt=args.prompt,
        timeout=args.timeout
    )
    
    # Exit with appropriate code
    sys.exit(0 if success else 1)


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        logger.warning("\n⚠️  Interrupted by user")
        sys.exit(130)
    except Exception as e:
        logger.error(f"Fatal error: {e}")
        import traceback
        logger.debug(traceback.format_exc())
        sys.exit(1)

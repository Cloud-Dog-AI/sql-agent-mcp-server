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
Test script: Check Ollama model availability and connection
Does NOT auto-pull unless explicitly requested via command-line option
"""
import sys
import os
import logging
import argparse
from pathlib import Path
import pytest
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
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Import the OllamaManager
from src.llm.ollama_manager import OllamaManager


def main():
    """Main test function"""
    
    parser = argparse.ArgumentParser(
        description='Check Ollama model availability and connection',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Check if model is available (no auto-pull)
  python3 tests/test_ollama_check_model.py --model qwen3:14b
  
  # Check and auto-pull if missing (takes 10-20 minutes)
  python3 tests/test_ollama_check_model.py --model qwen3:14b --auto-pull
  
  # Use custom Ollama URL
  python3 tests/test_ollama_check_model.py --base-url http://localhost:11434 --model qwen3:14b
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
        help='Model to check (default: %(default)s, env: OLLAMA_MODEL)'
    )
    
    parser.add_argument(
        '--auto-pull',
        action='store_true',
        help='Automatically pull model if not found (requires human confirmation)'
    )
    
    parser.add_argument(
        '--test-inference',
        action='store_true',
        help='Test model inference after loading'
    )
    
    parser.add_argument(
        '--verbose',
        action='store_true',
        help='Enable verbose logging'
    )
    
    args = parser.parse_args()
    
    # Set logging level
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)
    
    print("\n" + "="*70)
    print("  OLLAMA MODEL AVAILABILITY CHECK & VERIFICATION")
    print("="*70)
    
    # Initialize manager
    print(f"\n1. Initializing Ollama Manager...")
    print(f"   Base URL: {args.base_url}")
    print(f"   Auto-pull: {args.auto_pull}")
    
    manager = OllamaManager(
        base_url=args.base_url,
        logger=logger,
        auto_pull=args.auto_pull
    )
    
    # Test connection
    print(f"\n2. Testing connection to Ollama server...")
    if not manager.check_connection():
        print("❌ Failed to connect to Ollama server")
        print(f"   Please check: URL={args.base_url}, firewall, SSL certificate")
        return False
    
    # List available models
    print(f"\n3. Listing available models...")
    models = manager.list_models()
    if not models:
        print("⚠️  No models found in Ollama instance")
        print("   You may need to pull models manually")
    else:
        print(f"✅ Found {len(models)} model(s):")
        for i, model in enumerate(models, 1):
            marker = "✓ CHOSEN" if model == args.model else " "
            print(f"   {i:2}. {model:40} {marker}")
    
    # Check specific model
    print(f"\n4. Checking if model '{args.model}' is available...")
    if manager.model_exists(args.model):
        print(f"✅ Model '{args.model}' is AVAILABLE")
        
        # Get model info
        print(f"\n5. Retrieving model information...")
        info = manager.show_model_info(args.model)
        if info:
            print(f"✅ Model information retrieved")
            details = info.get('details', {})
            if details:
                print(f"   Format: {details.get('format', 'N/A')}")
                print(f"   Family: {details.get('family', 'N/A')}")
                print(f"   Parameters: {details.get('parameters', 'N/A')}")
        
        # Test inference if requested
        if args.test_inference:
            print(f"\n6. Testing model inference...")
            if manager.test_model_inference(args.model, timeout=120):
                print(f"✅ Inference test PASSED")
                return True
            else:
                print(f"❌ Inference test FAILED")
                return False
        else:
            print(f"\n✅ MODEL CHECK PASSED - '{args.model}' is ready to use!")
            print(f"   To test inference, run with: --test-inference")
            return True
            
    else:
        print(f"❌ Model '{args.model}' is NOT available")
        
        if args.auto_pull:
            print(f"\n5. Attempting to pull model '{args.model}'...")
            print(f"   ⏳ This may take 10-20 minutes...")
            
            if manager.pull_model(args.model, stream=True, max_wait=1200):
                print(f"✅ Model '{args.model}' downloaded and loaded successfully!")
                
                # Test inference after pulling
                if args.test_inference:
                    print(f"\n6. Testing model inference...")
                    if manager.test_model_inference(args.model, timeout=120):
                        print(f"✅ Inference test PASSED")
                        return True
                    else:
                        print(f"❌ Inference test FAILED")
                        return False
                else:
                    return True
            else:
                print(f"❌ Failed to pull model '{args.model}'")
                return False
        else:
            print(f"\n⚠️  Model not available. Options:")
            print(f"   1. Use: --auto-pull  (to automatically download)")
            print(f"   2. Pull manually: ollama pull {args.model}")
            print(f"   3. Set env var:  OLLAMA_AUTO_PULL=true")
            return False
    
    print("\n" + "="*70)


if __name__ == '__main__':
    try:
        success = main()
        print("\n" + "="*70)
        if success:
            print("✅ CHECK COMPLETE - SUCCESS")
        else:
            print("❌ CHECK COMPLETE - FAILED")
        print("="*70 + "\n")
        sys.exit(0 if success else 1)
    except KeyboardInterrupt:
        print("\n\n⚠️  Interrupted by user")
        sys.exit(130)
    except Exception as e:
        logger.error(f"Unexpected error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

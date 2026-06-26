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
IT2.7 Context Integrity Tests - __init__.py

Test suite for validating critical context management requirements:
1. In-memory context usage (never read from file after startup)
2. Incremental saves at all checkpoints
3. Resume from checkpoint on startup
4. Context file/memory consistency

Environment: private/env-test-it27 (10-table subset for fast builds)
"""

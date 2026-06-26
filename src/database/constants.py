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
Constants for database context building

This module contains shared constants used across context building and validation.
"""

# Core banned terms - universal generic words that should not appear as keywords
# These are words that are generic in ANY context and add no semantic value
# This list consolidates all banned terms used across context_builder.py and context_validator.py
CORE_BANNED_TERMS = {
    # Universal generic words (language-agnostic where possible)
    "data",
    "dataset",
    "table",
    "report",
    "reports",
    "the",
    "and",
    "of",
    "in",
    "for",
    "with",
    "by",
    # Context-specific but commonly generic (from original banned_terms lists)
    "trend",
    "trends",
    "ranking",
    "collapse",
    "country",
    "population",
    "metrics",  # Too generic - appears in many contexts
    "their",
    "based",
}

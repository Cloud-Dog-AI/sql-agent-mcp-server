# Copyright 2026 Cloud-Dog, Viewdeck Engineering Limited
# SPDX-License-Identifier: Apache-2.0
# Replaced by cloud_dog_idam domain compat layer (W28A-698a).
# This file re-exports for backward compatibility until storage_models.py
# is migrated in W28A-698b.

from src.auth.domain_compat import AgentApiKey as APIKey  # noqa: F401

__all__ = ["APIKey"]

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

"""Password Management - Hashing, validation, and strength checking."""

from cloud_dog_logging import get_logger
import re
from datetime import datetime
from typing import List, Optional, Tuple

from cloud_dog_idam.providers.local_password import LocalPasswordProvider, PasswordHasher

logger = get_logger(__name__)

try:
    from passlib.context import CryptContext
    HAS_PASSLIB = True
except ImportError:
    HAS_PASSLIB = False
    CryptContext = None  # type: ignore[assignment]

class PasswordManager:
    """Manages password hashing, verification, and strength validation."""
    
    def __init__(self, config: Optional[dict] = None):
        """
        Initialize PasswordManager
        
        Args:
            config: Configuration dict with password policy settings
        """
        self.config = config or {}
        
        # Password policy settings
        self.min_length = int(self.config.get('auth.password.min_length', 12))
        self.require_uppercase = self.config.get('auth.password.require_uppercase', True)
        self.require_lowercase = self.config.get('auth.password.require_lowercase', True)
        self.require_numbers = self.config.get('auth.password.require_numbers', True)
        self.require_special = self.config.get('auth.password.require_special', True)
        self.history_count = int(self.config.get('auth.password.history_count', 5))
        self.max_age_days = int(self.config.get('auth.password.max_age_days', 90))
        
        # Initialize password hashing context
        if HAS_PASSLIB:
            # Prefer argon2, fallback to bcrypt
            self.pwd_context = CryptContext(
                schemes=["argon2", "bcrypt"],
                deprecated="auto",
                argon2__memory_cost=65536,  # 64 MB
                argon2__time_cost=3,
                argon2__parallelism=4
            )
        else:
            self.pwd_context = None
            logger.warning("passlib not available; falling back to cloud_dog_idam PasswordHasher")

        self._idam_password_provider = LocalPasswordProvider(lambda _username: None)
        self._idam_password_hasher = PasswordHasher()
    
    def hash_password(self, password: str) -> str:
        """
        Hash a password
        
        Args:
            password: Plain text password
            
        Returns:
            Hashed password string
        """
        if not password:
            raise ValueError("Password cannot be empty")
        
        if HAS_PASSLIB and self.pwd_context:
            return self._idam_password_provider.hash_password(password)
        return self._idam_password_provider.hash_password(password)
    
    def password_matches(self, plain_password: str, hashed_password: str) -> bool:
        """
        Verify a password against a hash
        
        Args:
            plain_password: Plain text password
            hashed_password: Hashed password to verify against
            
        Returns:
            True if password matches, False otherwise
        """
        if not plain_password or not hashed_password:
            return False
        
        try:
            self._idam_password_hasher.verify(hashed_password, plain_password)
            return True
        except Exception as e:
            logger.error(f"Password verification error: {e}")
            return False
    
    def validate_password_strength(self, password: str) -> Tuple[bool, List[str]]:
        """
        Validate password strength against policy
        
        Args:
            password: Password to validate
            
        Returns:
            Tuple of (is_valid, list_of_errors)
        """
        errors = []
        
        # Check minimum length
        if len(password) < self.min_length:
            errors.append(f"Password must be at least {self.min_length} characters long")
        
        # Check for uppercase
        if self.require_uppercase and not re.search(r'[A-Z]', password):
            errors.append("Password must contain at least one uppercase letter")
        
        # Check for lowercase
        if self.require_lowercase and not re.search(r'[a-z]', password):
            errors.append("Password must contain at least one lowercase letter")
        
        # Check for numbers
        if self.require_numbers and not re.search(r'\d', password):
            errors.append("Password must contain at least one number")
        
        # Check for special characters
        if self.require_special and not re.search(r'[!@#$%^&*(),.?":{}|<>]', password):
            errors.append("Password must contain at least one special character")
        
        return (len(errors) == 0, errors)
    
    def check_password_history(self, password: str, password_history: List[str]) -> bool:
        """
        Check if password was recently used (to prevent reuse)
        
        Args:
            password: New password to check
            password_history: List of previous password hashes
            
        Returns:
            True if password is not in history, False if it was recently used
        """
        if not password_history:
            return True
        
        # Only check the most recent N passwords
        recent_history = password_history[-self.history_count:]
        
        for old_hash in recent_history:
            if self.password_matches(password, old_hash):
                return False  # Password was recently used
        
        return True  # Password is new
    
    def needs_renewal(self, password_changed_at: Optional[datetime], max_age_days: Optional[int] = None) -> bool:
        """
        Check if password needs renewal based on age
        
        Args:
            password_changed_at: When password was last changed
            max_age_days: Maximum age in days (overrides config)
            
        Returns:
            True if password needs renewal
        """
        if not password_changed_at:
            return True  # No password set, needs renewal
        
        max_age = max_age_days or self.max_age_days
        if max_age <= 0:
            return False  # No expiration
        
        age_days = (datetime.now() - password_changed_at).days
        return age_days >= max_age

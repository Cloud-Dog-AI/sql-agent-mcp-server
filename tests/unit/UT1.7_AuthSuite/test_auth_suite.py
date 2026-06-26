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

"""Comprehensive Test Suite for User Management System

This test suite can be run via API endpoints accessible from WebUI.
All tests are designed to be executable remotely via HTTP requests.
"""

# Covers: FR-28
# Covers: FR-29
# Covers: FR-30
# Covers: FR-33

import sys
import os
from pathlib import Path
import pytest
# Preserve any existing markers
_w28a_202_existing_pytestmark = globals().get("pytestmark", [])
if not isinstance(_w28a_202_existing_pytestmark, list):
    _w28a_202_existing_pytestmark = [_w28a_202_existing_pytestmark]
pytestmark = _w28a_202_existing_pytestmark + [pytest.mark.unit, pytest.mark.db, pytest.mark.fast]



# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

import json
import logging
from typing import Dict, List, Any, Optional
from datetime import datetime
from unittest.mock import Mock, patch
import sqlite3
import tempfile
import shutil

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    stream=sys.stdout,
    force=True
)
logger = logging.getLogger(__name__)


class AuthTestSuite:
    """Comprehensive test suite for user management system"""
    
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        """
        Initialize test suite
        
        Args:
            config: Optional configuration dict
        """
        self.config = config or {}
        self.results = {
            'unit_tests': [],
            'integration_tests': [],
            'e2e_tests': [],
            'security_tests': [],
            'summary': {
                'total': 0,
                'passed': 0,
                'failed': 0,
                'errors': []
            }
        }
        self.test_db_path = None
        self.test_db = None
    
    def setup_test_database(self) -> str:
        """Create temporary test database"""
        # Create temp directory
        temp_dir = tempfile.mkdtemp(prefix='auth_test_')
        self.test_db_path = os.path.join(temp_dir, 'test_auth.db')
        
        # Initialize user management
        from src.auth import UserDB, UserManager, GroupManager, APIKeyManager, PasswordManager
        
        db_uri = f"sqlite3://{self.test_db_path}"
        self.test_db = UserDB(db_uri)
        password_manager = PasswordManager(self.config)
        self.user_manager = UserManager(self.test_db, password_manager)
        self.group_manager = GroupManager(self.test_db)
        self.api_key_manager = APIKeyManager(self.test_db)
        
        return db_uri
    
    def cleanup_test_database(self):
        """Clean up test database"""
        if self.test_db_path and os.path.exists(self.test_db_path):
            temp_dir = os.path.dirname(self.test_db_path)
            try:
                shutil.rmtree(temp_dir)
            except Exception as e:
                logger.warning(f"Failed to cleanup test database: {e}")
    
    def run_unit_tests(self) -> Dict[str, Any]:
        """Run unit tests for models and managers"""
        logger.info("=" * 80)
        logger.info("RUNNING UNIT TESTS")
        logger.info("=" * 80)
        
        results = []
        
        # Test 1: User Model
        try:
            from src.auth.user import User
            user = User(
                id=1,
                username='testuser',
                name='Test User',
                email='test@example.com',
                is_system_admin=False
            )
            assert user.username == 'testuser'
            assert user.is_valid() == True
            user.disabled = True
            assert user.is_valid() == False
            results.append({'test': 'User Model', 'status': 'PASS', 'message': 'User model works correctly'})
        except Exception as e:
            results.append({'test': 'User Model', 'status': 'FAIL', 'message': str(e)})
        
        # Test 2: Group Model
        try:
            from src.auth.group import Group
            group = Group(id=1, name='testgroup', description='Test Group')
            assert group.name == 'testgroup'
            results.append({'test': 'Group Model', 'status': 'PASS', 'message': 'Group model works correctly'})
        except Exception as e:
            results.append({'test': 'Group Model', 'status': 'FAIL', 'message': str(e)})
        
        # Test 3: APIKey Model
        try:
            from src.auth.api_key import APIKey
            api_key = APIKey.generate(user_id=1, name='Test Key')
            assert api_key.plain_key is not None
            assert api_key.plain_key.startswith('sk_live_')
            assert len(api_key.plain_key) > 70
            # Test verification
            assert APIKey.verify_key(api_key.plain_key, api_key.key_hash) == True
            results.append({'test': 'APIKey Model', 'status': 'PASS', 'message': 'APIKey model works correctly'})
        except Exception as e:
            results.append({'test': 'APIKey Model', 'status': 'FAIL', 'message': str(e)})
        
        # Test 4: PasswordManager
        try:
            from src.auth.password_manager import PasswordManager
            pm = PasswordManager()
            # Test hashing
            hash1 = pm.hash_password('TestPassword123!')
            assert hash1 is not None
            # Test verification
            assert pm.verify_password('TestPassword123!', hash1) == True
            assert pm.verify_password('WrongPassword', hash1) == False
            # Test strength validation
            is_valid, errors = pm.validate_password_strength('Weak')
            assert is_valid == False
            is_valid, errors = pm.validate_password_strength('StrongPassword123!')
            assert is_valid == True
            results.append({'test': 'PasswordManager', 'status': 'PASS', 'message': 'PasswordManager works correctly'})
        except Exception as e:
            results.append({'test': 'PasswordManager', 'status': 'FAIL', 'message': str(e)})
        
        self.results['unit_tests'] = results
        return {'unit_tests': results, 'passed': sum(1 for r in results if r['status'] == 'PASS'), 'total': len(results)}
    
    def run_integration_tests(self) -> Dict[str, Any]:
        """Run integration tests"""
        logger.info("=" * 80)
        logger.info("RUNNING INTEGRATION TESTS")
        logger.info("=" * 80)
        
        results = []
        db_uri = self.setup_test_database()
        
        try:
            # Test 1: Create default group
            try:
                default_group = self.group_manager.ensure_default_group()
                assert default_group is not None
                assert default_group.name == 'default'
                results.append({'test': 'Create Default Group', 'status': 'PASS', 'message': 'Default group created'})
            except Exception as e:
                results.append({'test': 'Create Default Group', 'status': 'FAIL', 'message': str(e)})
            
            # Test 2: Create user
            try:
                user = self.user_manager.create_user(
                    username='testuser',
                    name='Test User',
                    email='test@example.com',
                    password='TestPassword123!',
                    groups=['default']
                )
                assert user.id is not None
                assert user.username == 'testuser'
                results.append({'test': 'Create User', 'status': 'PASS', 'message': f'User created with ID {user.id}'})
            except Exception as e:
                results.append({'test': 'Create User', 'status': 'FAIL', 'message': str(e)})
            
            # Test 3: User login
            try:
                user = self.user_manager.verify_password('testuser', 'TestPassword123!')
                assert user is not None
                assert user.username == 'testuser'
                results.append({'test': 'User Login', 'status': 'PASS', 'message': 'User login successful'})
            except Exception as e:
                results.append({'test': 'User Login', 'status': 'FAIL', 'message': str(e)})
            
            # Test 4: Create API key
            try:
                api_key = self.api_key_manager.create_api_key(
                    user_id=user.id,
                    name='Test API Key',
                    groups=['default']
                )
                assert api_key.plain_key is not None
                # Verify API key
                verified_key = self.api_key_manager.verify_api_key(api_key.plain_key)
                assert verified_key is not None
                assert verified_key.id == api_key.id
                results.append({'test': 'Create API Key', 'status': 'PASS', 'message': 'API key created and verified'})
            except Exception as e:
                results.append({'test': 'Create API Key', 'status': 'FAIL', 'message': str(e)})
            
            # Test 5: Group membership
            try:
                user_groups, admin_groups = self.group_manager.get_user_groups(user.id)
                assert len(user_groups) > 0
                assert any(g.name == 'default' for g in user_groups)
                results.append({'test': 'Group Membership', 'status': 'PASS', 'message': f'User in {len(user_groups)} groups'})
            except Exception as e:
                results.append({'test': 'Group Membership', 'status': 'FAIL', 'message': str(e)})
            
        finally:
            self.cleanup_test_database()
        
        self.results['integration_tests'] = results
        return {'integration_tests': results, 'passed': sum(1 for r in results if r['status'] == 'PASS'), 'total': len(results)}
    
    def run_e2e_tests(self) -> Dict[str, Any]:
        """Run end-to-end tests"""
        logger.info("=" * 80)
        logger.info("RUNNING END-TO-END TESTS")
        logger.info("=" * 80)
        
        results = []
        db_uri = self.setup_test_database()
        
        try:
            # Test 1: Full user lifecycle
            try:
                # Create user
                user = self.user_manager.create_user(
                    username='e2euser',
                    name='E2E User',
                    email='e2e@example.com',
                    password='E2EPassword123!',
                    groups=['default']
                )
                # Login
                logged_in = self.user_manager.verify_password('e2euser', 'E2EPassword123!')
                assert logged_in is not None
                # Create API key
                api_key = self.api_key_manager.create_api_key(user.id, 'E2E Key')
                # Use API key
                verified = self.api_key_manager.verify_api_key(api_key.plain_key)
                assert verified is not None
                # Disable user
                self.user_manager.disable_user(user.id)
                disabled_user = self.user_manager.get_user_by_id(user.id)
                assert disabled_user.disabled == True
                results.append({'test': 'Full User Lifecycle', 'status': 'PASS', 'message': 'Complete user lifecycle works'})
            except Exception as e:
                results.append({'test': 'Full User Lifecycle', 'status': 'FAIL', 'message': str(e)})
            
            # Test 2: Multi-user scenario
            try:
                user1 = self.user_manager.create_user('user1', 'User 1', 'user1@test.com', 'Pass123!', groups=['default'])
                user2 = self.user_manager.create_user('user2', 'User 2', 'user2@test.com', 'Pass123!', groups=['default'])
                assert user1.id != user2.id
                assert user1.username != user2.username
                results.append({'test': 'Multi-User Scenario', 'status': 'PASS', 'message': 'Multiple users can coexist'})
            except Exception as e:
                results.append({'test': 'Multi-User Scenario', 'status': 'FAIL', 'message': str(e)})
            
        finally:
            self.cleanup_test_database()
        
        self.results['e2e_tests'] = results
        return {'e2e_tests': results, 'passed': sum(1 for r in results if r['status'] == 'PASS'), 'total': len(results)}
    
    def run_security_tests(self) -> Dict[str, Any]:
        """Run security tests"""
        logger.info("=" * 80)
        logger.info("RUNNING SECURITY TESTS")
        logger.info("=" * 80)
        
        results = []
        db_uri = self.setup_test_database()
        
        try:
            from src.auth.password_manager import PasswordManager
            pm = PasswordManager()
            
            # Test 1: Password strength validation
            try:
                is_valid, errors = pm.validate_password_strength('weak')
                assert is_valid == False
                assert len(errors) > 0
                is_valid, errors = pm.validate_password_strength('StrongPassword123!')
                assert is_valid == True
                results.append({'test': 'Password Strength', 'status': 'PASS', 'message': 'Password strength validation works'})
            except Exception as e:
                results.append({'test': 'Password Strength', 'status': 'FAIL', 'message': str(e)})
            
            # Test 2: Account lockout
            try:
                user = self.user_manager.create_user('lockuser', 'Lock User', 'lock@test.com', 'LockPass123!', groups=['default'])
                # Try wrong password 5 times
                for i in range(5):
                    self.user_manager.verify_password('lockuser', 'WrongPassword')
                # Check if locked
                locked_user = self.user_manager.get_user_by_id(user.id)
                assert locked_user.locked_until is not None
                results.append({'test': 'Account Lockout', 'status': 'PASS', 'message': 'Account lockout works after 5 failed attempts'})
            except Exception as e:
                results.append({'test': 'Account Lockout', 'status': 'FAIL', 'message': str(e)})
            
            # Test 3: API key security
            try:
                user = self.user_manager.create_user('apiuser', 'API User', 'api@test.com', 'ApiPass123!', groups=['default'])
                api_key = self.api_key_manager.create_api_key(user.id, 'Secure Key')
                # Wrong key should fail
                verified = self.api_key_manager.verify_api_key('sk_live_wrong_key_12345')
                assert verified is None
                # Correct key should work
                verified = self.api_key_manager.verify_api_key(api_key.plain_key)
                assert verified is not None
                results.append({'test': 'API Key Security', 'status': 'PASS', 'message': 'API key verification is secure'})
            except Exception as e:
                results.append({'test': 'API Key Security', 'status': 'FAIL', 'message': str(e)})
            
        finally:
            self.cleanup_test_database()
        
        self.results['security_tests'] = results
        return {'security_tests': results, 'passed': sum(1 for r in results if r['status'] == 'PASS'), 'total': len(results)}
    
    def run_all_tests(self) -> Dict[str, Any]:
        """Run all test suites"""
        logger.info("=" * 80)
        logger.info("STARTING COMPREHENSIVE AUTH TEST SUITE")
        logger.info("=" * 80)
        
        start_time = datetime.now()
        
        # Run all test categories
        unit_results = self.run_unit_tests()
        integration_results = self.run_integration_tests()
        e2e_results = self.run_e2e_tests()
        security_results = self.run_security_tests()
        
        end_time = datetime.now()
        duration = (end_time - start_time).total_seconds()
        
        # Calculate summary
        total_tests = unit_results['total'] + integration_results['total'] + e2e_results['total'] + security_results['total']
        total_passed = unit_results['passed'] + integration_results['passed'] + e2e_results['passed'] + security_results['passed']
        total_failed = total_tests - total_passed
        
        # Collect all errors
        all_errors = []
        for category in [self.results['unit_tests'], self.results['integration_tests'], 
                        self.results['e2e_tests'], self.results['security_tests']]:
            for test in category:
                if test['status'] == 'FAIL':
                    all_errors.append(f"{test['test']}: {test['message']}")
        
        summary = {
            'total': total_tests,
            'passed': total_passed,
            'failed': total_failed,
            'duration_seconds': duration,
            'unit_tests': unit_results,
            'integration_tests': integration_results,
            'e2e_tests': e2e_results,
            'security_tests': security_results,
            'errors': all_errors,
            'status': 'PASS' if total_failed == 0 else 'FAIL'
        }
        
        self.results['summary'] = summary
        
        logger.info("=" * 80)
        logger.info(f"TEST SUITE COMPLETE: {total_passed}/{total_tests} passed in {duration:.2f}s")
        logger.info("=" * 80)
        
        return summary
    
    def get_results_json(self) -> str:
        """Get test results as JSON string"""
        return json.dumps(self.results, indent=2, default=str)


def run_tests_via_api(config: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """
    Run all tests and return results
    
    This function can be called from API endpoints for WebUI access
    """
    suite = AuthTestSuite(config)
    summary = suite.run_all_tests()
    return {
        'summary': summary,
        'detailed_results': suite.results
    }


if __name__ == "__main__":
    # Run tests if executed directly
    suite = AuthTestSuite()
    summary = suite.run_all_tests()
    print("\n" + "=" * 80)
    print("FINAL SUMMARY")
    print("=" * 80)
    print(json.dumps(summary, indent=2, default=str))
    sys.exit(0 if summary['failed'] == 0 else 1)

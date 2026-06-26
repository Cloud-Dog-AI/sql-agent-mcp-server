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
Common Environment Loading Module

Supports loading multiple environment files with proper precedence.
Used by all server startup scripts to ensure consistent environment handling.
"""

import argparse
import os
import posixpath
import sys
from typing import Any, Dict, List, Optional, Sequence, Set

AppLogger = Any


def _resolve_path(path: str, *, base: Optional[str] = None) -> str:
    if os.path.isabs(path):
        return path
    root = base or os.getcwd()
    return os.path.abspath(os.path.join(root, path))


def _exists(path: str) -> bool:
    return os.path.exists(path)


def _join(base: str, path: str) -> str:
    return os.path.join(base, path)


def _load_text(path: str) -> str:
    with open(path, encoding="utf-8") as handle:
        return handle.read()


class MultiEnvLoader:
    """Collects effective env-file values without mutating process state."""
    
    def __init__(self, logger: Optional[AppLogger] = None):
        if logger is None:
            from cloud_dog_logging import get_logger

            logger = get_logger(__name__)
        self.logger = logger
        self.loaded_files: List[str] = []
        self.loaded_vars: Dict[str, str] = {}
    
    def load_env_file(self, env_file: str) -> bool:
        """
        Load a single environment file
        
        Args:
            env_file: Path to environment file
            
        Returns:
            True if file was loaded successfully, False otherwise
        """
        env_path = _resolve_path(env_file, base=os.getcwd())
        if not _exists(env_path):
            self.logger.warning(f"Environment file not found: {env_file}")
            return False

        try:
            parsed = parse_env_file_values(env_path)
            self.loaded_vars.update(parsed)
            self.loaded_files.append(env_path)
            self.logger.info(f"Loaded environment file: {env_file}")
            return True
        except Exception as e:
            self.logger.error(f"Error loading environment file {env_file}: {e}")
            return False

    def _resolve_source_env_path(self, control_env_file: str, source_env_value: str) -> Optional[str]:
        """
        Resolve LOCAL_DOCKER_SOURCE_ENV relative to known roots.

        Resolution order:
        1. Path relative to control env file directory
        2. Path relative to current working directory
        3. Direct/absolute path as provided
        """
        source_env_value = str(source_env_value or "").strip().strip('"').strip("'")
        if not source_env_value:
            return None

        control_path = resolve_path(control_env_file, base=os.getcwd())
        candidates = [
            _join(posixpath.dirname(control_path), source_env_value),
            _join(os.getcwd(), source_env_value),
            _resolve_path(source_env_value, base=os.getcwd()) if not str(source_env_value).startswith("/") else str(source_env_value),
        ]
        for candidate in candidates:
            if _exists(candidate):
                return str(candidate)
        return None

    def _expand_env_indirection_chain(
        self,
        env_file: str,
        visiting: Optional[Set[str]] = None,
    ) -> List[str]:
        """
        Expand LOCAL_DOCKER_SOURCE_ENV indirection so server startup can use
        tests/env-* control profiles directly.
        """
        try:
            return expand_env_indirection_chain(env_file, visiting=visiting)
        except Exception as exc:  # noqa: BLE001
            self.logger.warning("Failed to expand env indirection for %s: %s", env_file, exc)
            return [str(env_file)]
    
    def load_multiple_env_files(self, env_files: List[str]) -> bool:
        """
        Load multiple environment files in order (first has lowest precedence)
        
        Args:
            env_files: List of environment file paths
            
        Returns:
            True if at least one file was loaded successfully
        """
        if not env_files:
            self.logger.info("No environment files specified")
            return True
        
        success = False
        self.logger.info(f"Loading {len(env_files)} environment files...")

        expanded_env_files = resolve_env_files(env_files)

        for env_file in expanded_env_files:
            if self.load_env_file(env_file):
                success = True
        
        if success:
            self.logger.info(f"Successfully loaded {len(self.loaded_files)} environment files")
            self.logger.info(f"Loaded {len(self.loaded_vars)} environment variables")
        else:
            self.logger.error("Failed to load any environment files")
        
        return success
    
    def get_loaded_summary(self) -> Dict[str, Any]:
        """Get summary of loaded files and variables"""
        return {
            'loaded_files': self.loaded_files.copy(),
            'loaded_vars': self.loaded_vars.copy(),
            'total_files': len(self.loaded_files),
            'total_vars': len(self.loaded_vars)
        }


def parse_env_file_values(env_file: str) -> Dict[str, str]:
    """
    Parse a shell-style env file into a dict without mutating os.environ.
    Mirrors MultiEnvLoader parsing behaviour for consistency.
    """
    parsed: Dict[str, str] = {}
    env_path = _resolve_path(env_file, base=os.getcwd())
    if not _exists(env_path):
        return parsed

    try:
        for line in _load_text(env_path).splitlines():
            line = line.strip()

            # Skip empty lines and comments
            if not line or line.startswith('#'):
                continue

            # Parse KEY=VALUE format
            if '=' not in line:
                continue

            key, value = line.split('=', 1)
            key = key.strip()
            value = value.strip()

            if not key:
                continue

            # Remove quotes if present
            if value.startswith('"') and value.endswith('"'):
                value = value[1:-1]
            elif value.startswith("'") and value.endswith("'"):
                value = value[1:-1]

            # Remove inline comments
            if '#' in value:
                value = value.split('#')[0].strip()

            parsed[key] = value
    except Exception:
        # Return best-effort parse (empty if read fails)
        return {}

    return parsed


def expand_env_indirection_chain(
    env_file: str,
    visiting: Optional[Set[str]] = None,
) -> List[str]:
    """
    Expand LOCAL_DOCKER_SOURCE_ENV indirection without mutating process state.
    """
    path = str(env_file)
    if visiting is None:
        visiting = set()
    if path in visiting:
        return [path]
    visiting.add(path)

    source_env_value = parse_env_file_values(path).get("LOCAL_DOCKER_SOURCE_ENV")
    if not source_env_value:
        return [path]

    source_env_value = str(source_env_value or "").strip().strip('"').strip("'")
    if not source_env_value:
        return [path]

    control_path = _resolve_path(path, base=os.getcwd())
    candidates = [
        _join(posixpath.dirname(control_path), source_env_value),
        _join(os.getcwd(), source_env_value),
        _resolve_path(source_env_value, base=os.getcwd()) if not str(source_env_value).startswith("/") else str(source_env_value),
    ]
    resolved_source = next((str(candidate) for candidate in candidates if _exists(candidate)), None)
    if not resolved_source:
        return [path]

    return expand_env_indirection_chain(resolved_source, visiting) + [path]


def resolve_env_files(env_files: Sequence[str]) -> List[str]:
    """
    Resolve a sequence of env files into deterministic load order.
    """
    expanded_env_files: List[str] = []
    seen: Set[str] = set()
    for env_file in env_files:
        if not env_file:
            continue
        for candidate in expand_env_indirection_chain(str(env_file)):
            if candidate in seen:
                continue
            seen.add(candidate)
            expanded_env_files.append(candidate)
    return expanded_env_files


def parse_multiple_env_args(args: Optional[List[str]] = None) -> List[str]:
    """
    Parse command line arguments to extract multiple --env parameters
    
    Args:
        args: List of command line arguments (defaults to sys.argv)
        
    Returns:
        List of environment file paths
    """
    if args is None:
        args = sys.argv[1:]  # Skip script name
    
    env_files = []
    i = 0
    while i < len(args):
        arg = args[i]
        
        if arg == '--env':
            if i + 1 < len(args):
                env_files.append(args[i + 1])
                i += 2
            else:
                raise ValueError("--env requires a file path")
        elif arg.startswith('--env='):
            env_files.append(arg[6:])  # Remove '--env=' prefix
            i += 1
        else:
            i += 1
    
    return env_files


def setup_multi_env_argument_parser(parser: argparse.ArgumentParser) -> argparse.ArgumentParser:
    """
    Add multiple --env argument support to an argument parser
    
    Args:
        parser: Existing argument parser
        
    Returns:
        Updated parser with multi-env support
    """
    parser.add_argument(
        '--env', 
        action='append', 
        dest='env_files',
        help='Environment file path (can be specified multiple times)'
    )
    return parser


def load_environment_from_args(args: argparse.Namespace, logger: Optional[AppLogger] = None) -> MultiEnvLoader:
    """
    Load environment files from parsed arguments
    
    Args:
        args: Parsed command line arguments with env_files attribute
        logger: Optional logger instance
        
    Returns:
        MultiEnvLoader instance with loaded environment
    """
    loader = MultiEnvLoader(logger)
    
    env_files = getattr(args, 'env_files', None) or []
    if not env_files and hasattr(args, 'env') and args.env:
        # Support legacy single env parameter
        env_files = [args.env]
    
    loader.load_multiple_env_files(env_files)
    return loader


# Convenience function for server startup scripts
def load_server_environment(env_files: List[str], server_name: str = "server") -> MultiEnvLoader:
    """
    Convenience function for server startup scripts to load environment
    
    Args:
        env_files: List of environment file paths
        server_name: Name of the server for logging
        
    Returns:
        MultiEnvLoader instance
    """
    logger = get_logger(f"{server_name}_startup")
    
    logger.info(f"Starting {server_name} with {len(env_files)} environment file(s)")
    
    loader = MultiEnvLoader(logger)
    loader.load_multiple_env_files(env_files)
    
    # Log summary
    summary = loader.get_loaded_summary()
    logger.info(f"Environment loading complete: {summary['total_files']} files, {summary['total_vars']} variables")
    
    return loader

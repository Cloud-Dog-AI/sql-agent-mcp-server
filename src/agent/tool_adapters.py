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
Tool Calling Adapters for Different LLM Formats

Supports multiple tool calling formats:
- Text-based (custom CONTEXT_QUERY format - works for qwen, most models)
- Ollama Functions (native Ollama function calling API)
- Harmony (GaNet format for gpt-oss:20b)
"""

import json
import re
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional

from cloud_dog_logging import AppLogger, get_logger

class ToolCallAdapter(ABC):
    """Base class for tool calling adapters"""
    
    def __init__(self, logger: Optional[AppLogger] = None):
        self.logger = logger or get_logger(__name__)
    
    @abstractmethod
    def format_tool_in_prompt(self, tool_description: str) -> str:
        """
        Format tool description for inclusion in system prompt
        
        Args:
            tool_description: Base tool description
            
        Returns:
            Formatted tool description for this adapter's format
        """
        pass
    
    @abstractmethod
    def format_tool_for_api(self, tools: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        """
        Format tools for LLM API call (if supported)
        
        Args:
            tools: List of tool definitions
            
        Returns:
            API payload addition (or None if tools go in prompt only)
        """
        pass
    
    @abstractmethod
    def detect_tool_calls(self, llm_response: str) -> List[Dict[str, Any]]:
        """
        Detect and extract tool calls from LLM response
        
        Args:
            llm_response: Raw LLM response text
            
        Returns:
            List of detected tool calls with parameters
        """
        pass
    
    @abstractmethod
    def format_tool_result(self, tool_name: str, result: str) -> str:
        """
        Format tool execution result for LLM
        
        Args:
            tool_name: Name of the tool that was called
            result: Tool execution result
            
        Returns:
            Formatted result to append to conversation
        """
        pass


class TextBasedToolAdapter(ToolCallAdapter):
    """
    Text-based tool calling (custom format)
    
    Format: CONTEXT_QUERY: {"query_type": "...", ...}
    Works with: qwen3, most models that follow instructions
    """
    
    def format_tool_in_prompt(self, tool_description: str) -> str:
        """Return tool description as-is for prompt inclusion"""
        return tool_description
    
    def format_tool_for_api(self, tools: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        """Text-based doesn't use API-level tools"""
        return None
    
    def detect_tool_calls(self, llm_response: str) -> List[Dict[str, Any]]:
        """Detect CONTEXT_QUERY: {...} patterns"""
        pattern = r'CONTEXT_QUERY:\s*(\{[^}]+\})'
        matches = re.findall(pattern, llm_response, re.MULTILINE)
        
        tool_calls = []
        for match in matches:
            try:
                params = json.loads(match)
                tool_calls.append({
                    'tool': 'query_database_context',
                    'parameters': params,
                    'raw_match': match
                })
            except json.JSONDecodeError as e:
                self.logger.error(f"Failed to parse CONTEXT_QUERY JSON: {e}")
        
        return tool_calls
    
    def format_tool_result(self, tool_name: str, result: str) -> str:
        """Format as CONTEXT_QUERY_RESULT"""
        return f"\n\nCONTEXT_QUERY_RESULT:\n{result}\n"


class OllamaFunctionAdapter(ToolCallAdapter):
    """
    Ollama native function calling API
    
    Uses Ollama's built-in function calling via 'tools' parameter
    Works with: Models that support Ollama function calling
    """
    
    def format_tool_in_prompt(self, tool_description: str) -> str:
        """Brief mention in prompt, full spec goes to API"""
        return """
## AVAILABLE TOOLS

You have access to the following tools via function calling:
- query_database_context: Query database metadata to find tables and fields

When you need to use a tool, call it using the function calling mechanism.
"""
    
    def format_tool_for_api(self, tools: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        """Format tools for Ollama API"""
        ollama_tools = []
        
        for tool in tools:
            ollama_tools.append({
                'type': 'function',
                'function': {
                    'name': tool['name'],
                    'description': tool['description'],
                    'parameters': tool['parameters']
                }
            })
        
        return {'tools': ollama_tools}
    
    def detect_tool_calls(self, llm_response: str) -> List[Dict[str, Any]]:
        """Ollama should return tool_calls in JSON response"""
        # This would be handled at the API response level
        # Not in text parsing
        return []
    
    def format_tool_result(self, tool_name: str, result: str) -> str:
        """Format for function calling continuation"""
        return f"\n\nFunction '{tool_name}' returned:\n{result}\n"


class HarmonyToolAdapter(ToolCallAdapter):
    """
    Harmony/GaNet format for gpt-oss:20b
    
    Uses structured channels: system, analysis, tool, final
    Works with: gpt-oss:20b and similar models
    """
    
    def format_tool_in_prompt(self, tool_description: str) -> str:
        """Format with Harmony structure"""
        return f"""
## AVAILABLE TOOLS [HARMONY FORMAT]

You can call tools using the following format:
```
<analysis>
[Your reasoning about why you need to call this tool]
</analysis>

<tool>
{{"name": "query_database_context", "parameters": {{"query_type": "...", ...}}}}
</tool>
```

### Tool: query_database_context

{tool_description}

**Important**: Use <tool> tags to call functions. Your analysis should go in <analysis> tags.
"""
    
    def format_tool_for_api(self, tools: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        """Harmony uses prompt-based tool calling"""
        return None
    
    def detect_tool_calls(self, llm_response: str) -> List[Dict[str, Any]]:
        """Detect <tool>...</tool> patterns"""
        pattern = r'<tool>\s*(\{.+?\})\s*</tool>'
        matches = re.findall(pattern, llm_response, re.DOTALL)
        
        tool_calls = []
        for match in matches:
            try:
                tool_call = json.loads(match)
                tool_calls.append({
                    'tool': tool_call.get('name', 'unknown'),
                    'parameters': tool_call.get('parameters', {}),
                    'raw_match': match
                })
            except json.JSONDecodeError as e:
                self.logger.error(f"Failed to parse Harmony tool call JSON: {e}")
        
        return tool_calls
    
    def format_tool_result(self, tool_name: str, result: str) -> str:
        """Format with Harmony result structure"""
        return f"""
<tool_result>
{{"tool": "{tool_name}", "result": {json.dumps(result)}}}
</tool_result>
"""


def get_tool_adapter(
    format_name: str,
    model_name: Optional[str] = None,
    logger: Optional[AppLogger] = None
) -> ToolCallAdapter:
    """
    Get appropriate tool adapter based on format or model
    
    Args:
        format_name: Tool calling format ('text-based', 'ollama-functions', 'harmony', 'auto')
        model_name: Model name for auto-detection
        logger: Logger instance
        
    Returns:
        ToolCallAdapter instance
    """
    logger = logger or get_logger(__name__)
    
    # Auto-detect based on model name
    if format_name == 'auto' and model_name:
        model_lower = model_name.lower()
        
        if 'gpt-oss' in model_lower or 'gptoss' in model_lower:
            logger.info(f"Auto-detected Harmony format for model: {model_name}")
            return HarmonyToolAdapter(logger)
        
        elif 'qwen' in model_lower or 'granite' in model_lower:
            logger.info(f"Auto-detected text-based format for model: {model_name}")
            return TextBasedToolAdapter(logger)
        
        else:
            logger.warning(f"Unknown model {model_name}, defaulting to text-based format")
            return TextBasedToolAdapter(logger)
    
    # Explicit format selection
    format_map = {
        'text-based': TextBasedToolAdapter,
        'text': TextBasedToolAdapter,
        'ollama-functions': OllamaFunctionAdapter,
        'ollama': OllamaFunctionAdapter,
        'harmony': HarmonyToolAdapter,
        'ganet': HarmonyToolAdapter,
    }
    
    adapter_class = format_map.get(format_name.lower())
    
    if not adapter_class:
        logger.warning(f"Unknown tool format '{format_name}', defaulting to text-based")
        adapter_class = TextBasedToolAdapter
    
    logger.info(f"Using {adapter_class.__name__} for tool calling")
    return adapter_class(logger)


# ============================================================================
# W28B-318 PS-96 agentic-strategy protocol adapters (I6 / I7)
#
# These bridge SQL-Agent's existing synchronous text-LLM (`LLMService.call_llm`,
# returns a string) and its query path to the async, structured-dict protocols
# that `cloud_dog_agent` loops (ReAct/CodeAct/RLM/Reflexion) require:
#   - cloud_dog_agent.protocols.LLMCaller.call(messages, tools) -> dict   (async)
#   - cloud_dog_agent.protocols.ToolExecutor.execute(tool_name, args) -> Any (async)
# The protocols are @runtime_checkable on method NAMES, so these duck-typed
# classes satisfy them without importing cloud_dog_agent here (keeping this
# widely-imported module free of the hard agentic dependency). The runner module
# performs the isinstance-compatible wiring.
# ============================================================================

import asyncio  # noqa: E402

# Match both <think>...</think> and <thinking>...</thinking> reasoning blocks
# (qwen-family reasoning models emit <thinking>; W28M-1624). Tolerant of an
# unterminated trailing block so a truncated reasoning preamble is still removed.
_THINK_RE = re.compile(r"<think(?:ing)?>.*?(?:</think(?:ing)?>|$)", re.DOTALL | re.IGNORECASE)

# Structured-output contract injected into the prompt. The cloud_dog_agent loops
# read these keys: ReAct -> reasoning/tool_call/final_answer; CodeAct ->
# code/final_answer; Reflexion -> critique/should_retry/refined_prompt; RLM ->
# subtasks/final_answer. The model fills only the keys relevant to its turn.
_STRUCTURED_OUTPUT_INSTRUCTION = (
    "\n\nRespond with ONE JSON object only (no prose, no markdown fences). "
    "Use only the keys relevant to your decision:\n"
    '  {"reasoning": "<your reasoning>",\n'
    '   "tool_call": {"name": "<tool>", "arguments": {...}}   // to call a tool\n'
    '   "final_answer": "<answer>"                            // when finished\n'
    '   "code": "<python code>"                               // for code execution\n'
    '   "subtasks": ["<sub-question>", ...]                   // to decompose\n'
    '   "critique": "<critique>", "should_retry": false, "refined_prompt": "<...>"}\n'
    "Emit final_answer as soon as you can answer. Omit keys you are not using."
)


def _strip_think(text: str) -> str:
    return _THINK_RE.sub("", text or "").strip()


def _extract_json_object(text: str) -> Optional[Dict[str, Any]]:
    """Best-effort extraction of the first balanced JSON object from LLM text.

    Tolerates ```json fences and leading/trailing prose. Returns None if no
    parseable object is found."""
    if not text:
        return None
    cleaned = text.strip()
    # Strip markdown code fences if present.
    fence = re.search(r"```(?:json)?\s*(.*?)```", cleaned, re.DOTALL | re.IGNORECASE)
    if fence:
        cleaned = fence.group(1).strip()
    start = cleaned.find("{")
    if start == -1:
        return None
    depth = 0
    in_str = False
    esc = False
    for i in range(start, len(cleaned)):
        ch = cleaned[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                candidate = cleaned[start : i + 1]
                try:
                    obj = json.loads(candidate)
                    return obj if isinstance(obj, dict) else None
                except (ValueError, TypeError):
                    return None
    return None


def _render_messages(messages: List[Dict[str, Any]]) -> str:
    """Flatten a chat-message list into a single prompt for call_llm."""
    parts: List[str] = []
    for msg in messages or []:
        role = str(msg.get("role", "user")).upper()
        content = msg.get("content", "")
        if not isinstance(content, str):
            content = json.dumps(content, default=str)
        parts.append(f"{role}: {content}")
    return "\n\n".join(parts)


class AgentStrategyLLMCaller:
    """W28B-318 I7 — cloud_dog_agent.protocols.LLMCaller implementation.

    Wraps SQL-Agent's existing `LLMService.call_llm` (synchronous, returns a
    string) and presents the async, structured-dict `call(messages, tools)`
    contract the cloud_dog_agent strategy loops require. Uses the SAME LLM
    credentials/config as the rest of SQL-Agent — no new auth path."""

    def __init__(
        self,
        llm_service: Any,
        *,
        system_prompt: Optional[str] = None,
        timeout: int = 360,
        temperature: Optional[float] = None,
        logger: Optional[AppLogger] = None,
    ) -> None:
        self._llm_service = llm_service
        self._system_prompt = system_prompt
        self._timeout = timeout
        self._temperature = temperature
        self.logger = logger or get_logger(__name__)

    async def call(
        self,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        prompt = _render_messages(messages)
        if tools:
            prompt += "\n\nAvailable tools:\n" + json.dumps(tools, default=str)
        prompt += _STRUCTURED_OUTPUT_INSTRUCTION

        def _invoke() -> str:
            result = self._llm_service.call_llm(
                prompt,
                system_prompt=self._system_prompt,
                timeout=self._timeout,
                temperature=self._temperature,
                stream=False,
            )
            return result if isinstance(result, str) else "".join(result)

        raw = await asyncio.to_thread(_invoke)
        text = _strip_think(raw)
        parsed = _extract_json_object(text)
        if parsed is None:
            # No structured object — treat the plain text as a final answer so
            # the loop terminates gracefully rather than erroring.
            return {"final_answer": text, "reasoning": text}
        return parsed


class AgentStrategyToolExecutor:
    """W28B-318 I6 — cloud_dog_agent.protocols.ToolExecutor implementation.

    Executes the two tools the SQL-Agent strategy loops use:
      - `query_database` -> SQL-Agent's own simple query() path (post-auth,
        through sql_validator/sql_normalizer). Self-call, never a new SQL path.
      - `execute_code`   -> Code Runner MCP (sandboxed), via an injected client.
    Delegates to existing auth-checked paths; raises on an unknown tool."""

    _QUERY_TOOLS = {"query_database", "query", "sql_query", "query_database_v2"}
    _CODE_TOOLS = {"execute_code", "run_code", "code", "code_runner"}

    def __init__(
        self,
        agent: Any,
        *,
        code_runner: Optional[Any] = None,
        logger: Optional[AppLogger] = None,
    ) -> None:
        self._agent = agent
        self._code_runner = code_runner
        self.logger = logger or get_logger(__name__)

    async def execute(self, tool_name: str, arguments: Dict[str, Any]) -> Any:
        name = (tool_name or "").strip().lower()
        arguments = arguments or {}
        if name in self._QUERY_TOOLS:
            question = arguments.get("question") or arguments.get("query") or ""

            def _run_simple() -> Any:
                return self._agent.query(question, agent_strategy="simple")

            result = await asyncio.to_thread(_run_simple)
            if isinstance(result, dict):
                return result.get("answer") or result.get("response") or result.get("error") or result
            return result
        if name in self._CODE_TOOLS:
            if self._code_runner is None:
                raise RuntimeError(
                    "CodeAct requires a configured Code Runner MCP client "
                    "(agent.codeact.code_runner_url / code_runner_api_key)"
                )
            code = arguments.get("code", "")
            runtime = arguments.get("runtime", "python")
            return await self._code_runner.execute_code(code, runtime=runtime)
        raise ValueError(f"Unknown tool for agent strategy: {tool_name}")

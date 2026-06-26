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
Replacement method for sql_agent.py _detect_and_execute_context_queries
This uses the new adapter pattern
"""

from typing import Optional

def _detect_and_execute_context_queries_NEW(self, llm_response: str, job_id: Optional[str] = None):
    """
    Detect and execute any context queries in the LLM response (using adapter)
    
    Args:
        llm_response: The LLM's response text
        job_id: Job ID for logging
        
    Returns:
        Tuple of (modified_response, list of context query results)
    """
    if not self.context_query_enabled or not self.context_query_tool:
        return llm_response, []
    
    context_results = []
    modified_response = llm_response
    
    # Use adapter to detect tool calls
    tool_calls = self.tool_adapter.detect_tool_calls(llm_response)
    
    if tool_calls:
        if job_id:
            self.logger.info(f"[{job_id}] Found {len(tool_calls)} tool call(s) via {self.tool_adapter.__class__.__name__}")
        else:
            self.logger.info(f"Found {len(tool_calls)} tool call(s)")
        
        for tool_call in tool_calls:
            try:
                tool_name = tool_call['tool']
                params = tool_call['parameters']
                
                if tool_name == 'query_database_context':
                    query_type = params.get('query_type')
                    table_name = params.get('table_name')
                    search_term = params.get('search_term')
                    
                    if job_id:
                        self.logger.info(f"[{job_id}] Executing context query: type={query_type}, table={table_name}, search={search_term}")
                    
                    # Execute context query
                    result = self.context_query_tool.query_context(
                        query_type=query_type,
                        table_name=table_name,
                        search_term=search_term
                    )
                    
                    context_results.append(result)
                    
                    # Format result using adapter
                    formatted_result = self.tool_adapter.format_tool_result(tool_name, result)
                    
                    # Replace tool call with result (adapter-specific)
                    if 'raw_match' in tool_call:
                        # For text-based, we need to find and replace the marker
                        modified_response = modified_response.replace(
                            f"CONTEXT_QUERY: {tool_call['raw_match']}",
                            formatted_result
                        )
                    else:
                        # For other formats, append result
                        modified_response = f"{modified_response}{formatted_result}"
                    
                    if job_id:
                        self.logger.info(f"[{job_id}] Context query result: {len(result)} chars")
                
            except Exception as e:
                if job_id:
                    self.logger.error(f"[{job_id}] Failed to execute tool call: {e}")
                else:
                    self.logger.error(f"Failed to execute tool call: {e}")
    
    return modified_response, context_results

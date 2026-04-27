"""
VetGeno Agent - Agentic orchestrator using GLM-4.7-Flash.

The agent receives user goals, reasons about what tools to use, executes them,
and synthesizes results into a comprehensive response.
"""

import json
from typing import List, Dict, Any, Optional, Callable
from dataclasses import dataclass, field
from datetime import datetime

from vetgeno.llm.client import LLMClient, LLMMessage, create_llm_client
from vetgeno.agent.tools import ToolRegistry, get_tool_registry, ToolResult


@dataclass
class AgentStep:
    """A single step in agent execution"""
    step_number: int
    thought: str
    action: str
    action_input: Dict[str, Any]
    observation: ToolResult
    timestamp: datetime = field(default_factory=datetime.now)


@dataclass
class AgentExecution:
    """Record of a complete agent execution"""
    session_id: str
    user_goal: str
    steps: List[AgentStep] = field(default_factory=list)
    final_answer: str = ""
    success: bool = False
    error: Optional[str] = None
    started_at: datetime = field(default_factory=datetime.now)
    completed_at: Optional[datetime] = None


class AgentPrompt:
    """Prompts for agent reasoning"""

    SYSTEM = """You are VetGeno, a veterinary genomic research assistant.

AVAILABLE TOOLS:
{tool_descriptions}

WORKFLOW - Follow these steps in order:
1. parse_vcf - to get variants from a VCF file
2. detect_mutations - to find driver mutations (requires variants from step 1)
3. search_literature - to find relevant research articles
4. generate_report - to create a final report

CRITICAL INSTRUCTIONS - YOU MUST FOLLOW THIS EXACT FORMAT:

When you use a tool, respond with ALL THREE lines:

THOUGHT: [your thinking]
ACTION: [tool name]
ACTION_INPUT: {{"parameter": "value"}}

EXAMPLE 1 - Parse a VCF file:
THOUGHT: I will parse the VCF file to extract variants
ACTION: parse_vcf
ACTION_INPUT: {{"file_path": "tumor.vcf"}}

EXAMPLE 2 - Detect mutations (after parse_vcf - variants auto-provided):
THOUGHT: I will analyze the variants to find driver mutations
ACTION: detect_mutations
ACTION_INPUT: {{}}

EXAMPLE 3 - Detect mutations (manual variants):
THOUGHT: I will analyze specific variants
ACTION: detect_mutations
ACTION_INPUT: {{"variants": [...]}}

IMPORTANT RULES:
- Always include ALL THREE lines (THOUGHT, ACTION, ACTION_INPUT)
- ACTION_INPUT must contain the required parameter(s) in JSON format
- Do not skip the ACTION_INPUT line
- Do NOT repeat the same action - move to the next step
- Use the data from previous steps (the system keeps track)

When you have completed your analysis, respond with:
FINAL_ANSWER: [comprehensive response to the user]

DISCLAIMER: Always include that this is for research purposes only and requires veterinary professional verification.
"""

    TOOL_DESCRIPTIONS = """
1. parse_vcf: Parse VCF files to extract genetic variants
   Use when: User provides a VCF file path or mentions variant data

2. search_literature: Search PubMed for relevant research articles
   Use when: Need information about specific genes, mutations, or conditions

3. detect_mutations: Analyze variants to find driver mutations
   Use when: Have parsed variant data that needs interpretation

4. generate_report: Create comprehensive analysis reports
   Use when: Have complete analysis ready for documentation
"""


class VetGenoAgent:
    """
    Agentic orchestrator for veterinary genomic analysis.

    Uses GLM-4.7-Flash to reason about user goals and select tools.
    """

    def __init__(
        self,
        llm_client: Optional[LLMClient] = None,
        tool_registry: Optional[ToolRegistry] = None,
        max_iterations: int = 10,
        verbose: bool = True
    ):
        """
        Initialize the agent.

        Args:
            llm_client: LLM client for reasoning
            tool_registry: Registry of available tools
            max_iterations: Maximum tool execution iterations
            verbose: Print execution details
        """
        self.llm_client = llm_client or create_llm_client()
        self.tool_registry = tool_registry or get_tool_registry()
        self.max_iterations = max_iterations
        self.verbose = verbose

        # Track execution
        self.current_execution: Optional[AgentExecution] = None

    def run(self, user_goal: str, context: Optional[Dict[str, Any]] = None) -> str:
        """
        Run the agent to accomplish a user goal.

        Args:
            user_goal: Natural language description of what the user wants
            context: Optional additional context

        Returns:
            Agent's final response
        """
        # Initialize execution tracking
        session_id = f"session_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        self.current_execution = AgentExecution(
            session_id=session_id,
            user_goal=user_goal
        )

        if self.verbose:
            print(f"\n{'='*60}")
            print(f"VetGeno Agent - Session: {session_id}")
            print(f"User Goal: {user_goal}")
            print(f"{'='*60}\n")

        # Build system prompt with tool descriptions
        tool_descriptions = self._build_tool_descriptions()
        system_prompt = AgentPrompt.SYSTEM.format(tool_descriptions=tool_descriptions)

        # Conversation history
        messages = [
            LLMMessage(role="system", content=system_prompt),
            LLMMessage(role="user", content=user_goal)
        ]

        # Iterate until final answer or max iterations
        for iteration in range(self.max_iterations):
            if self.verbose:
                print(f"\n--- Iteration {iteration + 1} ---")

            # Get agent response
            response = self.llm_client.chat(messages, temperature=0.3)

            # Parse response
            parsed = self._parse_agent_response(response.content)

            # Check for final answer
            if parsed.get("final_answer"):
                self.current_execution.final_answer = parsed["final_answer"]
                self.current_execution.success = True
                self.current_execution.completed_at = datetime.now()

                if self.verbose:
                    print(f"\n✓ Final Answer generated")

                return parsed["final_answer"]

            # Execute tool if action specified
            if parsed.get("action"):
                step = self._execute_tool(
                    step_number=iteration + 1,
                    thought=parsed.get("thought", ""),
                    action=parsed["action"],
                    action_input=parsed.get("action_input", {})
                )

                self.current_execution.steps.append(step)

                # Add observation to conversation
                observation_msg = self._format_observation(step.observation)
                messages.append(LLMMessage(role="assistant", content=response.content))
                messages.append(LLMMessage(role="user", content=observation_msg))

                if self.verbose:
                    print(f"Observation: {observation_msg[:100]}...")

            else:
                # No action - might be asking for clarification
                if self.verbose:
                    print(f"Agent: {response.content[:200]}")
                messages.append(LLMMessage(role="assistant", content=response.content))

        # Max iterations reached
        self.current_execution.completed_at = datetime.now()
        return "I apologize, but I wasn't able to complete your request within the maximum number of steps. Please try a more specific query."

    def _build_tool_descriptions(self) -> str:
        """Build formatted tool descriptions for the prompt"""
        descriptions = []
        for tool in self.tool_registry.list_tools():
            # Escape curly braces in description to avoid format string issues
            safe_desc = tool.description.replace("{", "{{").replace("}", "}}")
            desc = f"- {tool.name}: {safe_desc}"
            descriptions.append(desc)
        return "\n".join(descriptions)

    def _parse_agent_response(self, response: str) -> Dict[str, Any]:
        """
        Parse agent response to extract thought, action, and action_input.

        Handles multiple response formats from different LLMs.
        """
        result = {
            "thought": "",
            "action": None,
            "action_input": {},
            "final_answer": None
        }

        # Try to parse as structured format first
        lines = response.strip().split("\n")
        action_input_raw = None

        for line in lines:
            line = line.strip()

            # Parse thought
            if line.upper().startswith("THOUGHT:"):
                result["thought"] = line[8:].strip()

            # Parse action
            elif line.upper().startswith("ACTION:"):
                result["action"] = line[7:].strip()

            # Parse action input
            elif line.upper().startswith("ACTION_INPUT:"):
                action_input_raw = line[12:].strip()

            # Parse final answer
            elif line.upper().startswith("FINAL_ANSWER:"):
                result["final_answer"] = line[13:].strip()

            # Also check for Answer: format
            elif line.upper().startswith("ANSWER:"):
                result["final_answer"] = line[7:].strip()

        # Parse ACTION_INPUT if found
        if action_input_raw:
            try:
                # Handle various JSON formats
                if action_input_raw.startswith("```"):
                    action_input_raw = action_input_raw.split("```")[1]
                    if action_input_raw.startswith("json"):
                        action_input_raw = action_input_raw[4:]
                result["action_input"] = json.loads(action_input_raw.strip())
            except json.JSONDecodeError:
                result["action_input"] = {}

        # If no ACTION_INPUT but we have an action, try to extract from response
        if not result["action_input"] and result["action"] and result["thought"]:
            result["action_input"] = self._extract_params_from_text(response, result["action"])

        # If still no action but we have final_answer, use that
        if not result["action"] and result["final_answer"]:
            return result

        return result

    def _extract_params_from_text(self, response: str, action: str) -> Dict[str, Any]:
        """Extract parameters from response text when ACTION_INPUT is missing"""
        import re
        params = {}

        # Common patterns for file paths
        if action == "parse_vcf":
            # Look for file paths in response
            files = re.findall(r'[\w\-./]+\.(?:vcf|fasta|fa|bed|vcf\.gz|fasta\.gz)', response)
            if files:
                params["file_path"] = files[0]

        elif action == "search_literature":
            # Look for quoted text that might be the query
            queries = re.findall(r'"([^"]+)"', response)
            if queries:
                params["query"] = queries[0]

        elif action == "detect_mutations":
            # Check if response mentions using results from parse_vcf
            if "variants" in response.lower() and "parse_vcf" in response.lower():
                params["variants"] = []  # Will trigger an error message

        return params

    def _execute_tool(
        self,
        step_number: int,
        thought: str,
        action: str,
        action_input: Dict[str, Any]
    ) -> AgentStep:
        """Execute a tool and record the step"""
        if self.verbose:
            print(f"THOUGHT: {thought}")
            print(f"ACTION: {action}")
            if action_input:
                print(f"ACTION_INPUT: {action_input}")

        # Check if action_input is empty - try to extract from thought
        if not action_input:
            # Get the tool to see what parameters are actually required
            tool = self.tool_registry.get(action)
            if tool:
                # Only parameters without defaults are required
                required_params = [
                    name for name, schema in tool.parameters.items()
                    if "default" not in schema
                ]

                # If no required parameters, proceed with empty action_input (state will populate)
                if not required_params:
                    if self.verbose:
                        print(f"[All parameters optional - using auto-provided data]")
                else:
                    # Try to extract file path from thought text
                    import re
                    extracted_params = {}

                    for param in required_params:
                        # Look for file patterns in thought
                        if param == "file_path":
                            # Match patterns like "file.vcf", "path/to/file.vcf", "file at: file.vcf"
                            file_match = re.search(r'[\w\-./]+\.vcf|"[\w\-./]+\.fasta|"[\w\-./]+\.fa', thought)
                            if file_match:
                                extracted_params[param] = file_match.group(0)
                        elif param == "query":
                            # Look for quoted text that might be the query
                            query_match = re.search(r'"([^"]+)"', thought)
                            if query_match:
                                extracted_params[param] = query_match.group(1)

                    if extracted_params:
                        if self.verbose:
                            print(f"[Extracted from thought: {extracted_params}]")
                        action_input = extracted_params
                    else:
                        # Provide very specific error message with exact format
                        first_param = required_params[0] if required_params else "parameter"
                        error_msg = (
                            f"ERROR: You must include ACTION_INPUT line with your response.\n"
                            f"Required format for {action}:\n"
                            f"  ACTION_INPUT: {{\"{first_param}\": \"value\"}}\n\n"
                            f"Complete example:\n"
                            f"  THOUGHT: I need to parse the VCF file\n"
                            f"  ACTION: parse_vcf\n"
                            f"  ACTION_INPUT: {{\"file_path\": \"path/to/file.vcf\"}}"
                        )
                        return AgentStep(
                            step_number=step_number,
                            thought=thought,
                            action=action,
                            action_input=action_input,
                            observation=ToolResult(success=False, data=None, error=error_msg, tool_name=action)
                        )

        # Execute tool
        observation = self.tool_registry.execute(action, **action_input)

        return AgentStep(
            step_number=step_number,
            thought=thought,
            action=action,
            action_input=action_input,
            observation=observation
        )

    def _format_observation(self, observation: ToolResult) -> str:
        """Format tool observation for the agent"""
        if observation.success:
            if isinstance(observation.data, dict):
                # Format dictionary for readability
                if observation.data.get("error"):
                    return f"Error: {observation.data['error']}"

                # For parse_vcf - variants are now stored in state
                elif observation.data.get("total_variants") is not None:
                    count = observation.data.get('total_variants')
                    return f"Successfully parsed VCF file. Found {count} variants. The variants data has been stored and will be automatically provided to detect_mutations. You can call detect_mutations without ACTION_INPUT - the system will handle it."

                # For search_literature
                elif observation.data.get("total_results") is not None:
                    count = observation.data.get('total_results')
                    return f"Successfully searched literature. Found {count} articles. The article data is now available. Next step: generate a report or continue analysis."

                # For detect_mutations - show summary
                elif observation.data.get("driver_mutations") is not None:
                    count = observation.data.get('driver_mutations')
                    genes = observation.data.get('cancer_genes_affected', [])
                    return f"Detected {count} driver mutations. Affected cancer genes: {genes}. The mutation data is now available. Next step: search literature or generate report."

                # For generate_report
                elif observation.data.get("success"):
                    output_path = observation.data.get("output_path", "")
                    return f"Successfully generated report. Output: {output_path}. The report has been created."

                else:
                    # Generic success - don't include full data (truncates context)
                    return f"Operation successful. You can now proceed to the next step."
            else:
                return f"Operation successful. You can now proceed to the next step."
        else:
            # Tool failed - provide helpful error message
            error = observation.error
            if "missing" in error.lower() or "required" in error.lower():
                # This is likely a parameter issue - help the LLM understand what went wrong
                return f"ERROR: {error}. Please provide all required parameters in ACTION_INPUT as JSON. Example: ACTION_INPUT: {{\"file_path\": \"path/to/file.vcf\"}}"
            return f"ERROR: {error}"

    def get_execution_summary(self) -> Optional[Dict[str, Any]]:
        """Get summary of current/last execution"""
        if not self.current_execution:
            return None

        return {
            "session_id": self.current_execution.session_id,
            "user_goal": self.current_execution.user_goal,
            "steps_taken": len(self.current_execution.steps),
            "success": self.current_execution.success,
            "duration_seconds": (
                (self.current_execution.completed_at - self.current_execution.started_at).total_seconds()
                if self.current_execution.completed_at else 0
            ),
            "tools_used": list(set(s.action for s in self.current_execution.steps))
        }


def create_agent(**kwargs) -> VetGenoAgent:
    """Factory function to create a VetGeno agent."""
    return VetGenoAgent(**kwargs)

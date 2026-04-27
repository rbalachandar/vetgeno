"""
Agentic tool definitions for VetGeno.

Defines tools that the LLM agent can call to perform genomic analysis,
literature search, and report generation.
"""

import json
from typing import Optional, List, Dict, Any, Callable
from dataclasses import dataclass, field
from pathlib import Path
from datetime import datetime


@dataclass
class ToolResult:
    """Result from tool execution"""
    success: bool
    data: Any
    error: Optional[str] = None
    tool_name: str = ""
    execution_time: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "success": self.success,
            "data": self.data,
            "error": self.error,
            "tool_name": self.tool_name,
            "execution_time": self.execution_time
        }

    def to_llm_format(self) -> str:
        """Format for LLM consumption"""
        if self.success:
            if isinstance(self.data, (dict, list)):
                return json.dumps(self.data, indent=2, default=str)
            return str(self.data)
        return f"Error: {self.error}"


@dataclass
class ToolDefinition:
    """Definition of an available tool"""
    name: str
    description: str
    parameters: Dict[str, Any]
    function: Callable
    category: str = "general"

    def to_llm_schema(self) -> Dict[str, Any]:
        """Convert to schema for LLM function calling"""
        # Only mark parameters as required if they don't have a default value
        required_params = [
            name for name, schema in self.parameters.items()
            if "default" not in schema
        ]

        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": {
                    "type": "object",
                    "properties": self.parameters,
                    "required": required_params
                }
            }
        }


class ToolRegistry:
    """Registry of available tools for the agent"""

    def __init__(self):
        self._tools: Dict[str, ToolDefinition] = {}
        self._state: Dict[str, Any] = {}  # Store state between tool calls
        self._register_default_tools()

    def register(self, tool: ToolDefinition) -> None:
        """Register a new tool"""
        self._tools[tool.name] = tool

    def get(self, name: str) -> Optional[ToolDefinition]:
        """Get a tool by name"""
        return self._tools.get(name)

    def list_tools(self, category: Optional[str] = None) -> List[ToolDefinition]:
        """List all tools, optionally filtered by category"""
        tools = list(self._tools.values())
        if category:
            tools = [t for t in tools if t.category == category]
        return tools

    def get_tool_schemas(self) -> List[Dict[str, Any]]:
        """Get all tool schemas for LLM function calling"""
        return [t.to_llm_schema() for t in self._tools.values()]

    def execute(self, name: str, **kwargs) -> ToolResult:
        """Execute a tool by name with automatic state management"""
        tool = self.get(name)
        if not tool:
            return ToolResult(
                success=False,
                data=None,
                error=f"Tool '{name}' not found",
                tool_name=name
            )

        # Auto-populate variants from state for detect_mutations
        if name == "detect_mutations" and "variants" not in kwargs and "variants" in self._state:
            kwargs["variants"] = self._state["variants"]

        # Auto-populate mutations from state for generate_report
        if name == "generate_report" and "mutations" not in kwargs and "mutations" in self._state:
            kwargs["mutations"] = self._state["mutations"]

        # Auto-populate articles from state for generate_report
        if name == "generate_report" and "articles" not in kwargs and "articles" in self._state:
            kwargs["articles"] = self._state["articles"]

        try:
            start_time = datetime.now().timestamp()
            result = tool.function(**kwargs)
            execution_time = datetime.now().timestamp() - start_time

            # Store state from parse_vcf
            if name == "parse_vcf" and isinstance(result, dict) and result.get("variants"):
                self._state["variants"] = result["variants"]

            # Store state from detect_mutations
            if name == "detect_mutations" and isinstance(result, dict) and result.get("mutations"):
                self._state["mutations"] = result["mutations"]

            # Store state from search_literature
            if name == "search_literature" and isinstance(result, dict) and result.get("articles"):
                self._state["articles"] = result["articles"]

            return ToolResult(
                success=True,
                data=result,
                tool_name=name,
                execution_time=execution_time
            )
        except Exception as e:
            return ToolResult(
                success=False,
                data=None,
                error=str(e),
                tool_name=name
            )

    def _register_default_tools(self) -> None:
        """Register default VetGeno tools"""

        # Import tool implementations
        from vetgeno.agent.tool_functions import (
            parse_vcf_file,
            search_pubmed,
            detect_mutations,
            generate_report
        )

        # Register each tool
        self.register(ToolDefinition(
            name="parse_vcf",
            description="Parse a VCF (Variant Call Format) file to extract genetic variants. "
                       "Use this when you have a VCF file that needs to be analyzed. "
                       "Required: file_path. Optional: sample_id.",
            parameters={
                "file_path": {
                    "type": "string",
                    "description": "Path to the VCF file to parse"
                },
                "sample_id": {
                    "type": "string",
                    "description": "Optional sample identifier",
                    "default": ""
                }
            },
            function=parse_vcf_file,
            category="genomic"
        ))

        self.register(ToolDefinition(
            name="search_literature",
            description="Search PubMed and veterinary literature databases for relevant research articles. "
                       "Use this to find information about specific genes, mutations, or conditions. "
                       "Required: query. Optional: max_results, species.",
            parameters={
                "query": {
                    "type": "string",
                    "description": "Search query (e.g., 'KIT mutation mast cell tumor dog')"
                },
                "max_results": {
                    "type": "integer",
                    "description": "Maximum number of results (default: 10)",
                    "default": 10
                },
                "species": {
                    "type": "string",
                    "description": "Filter by species (e.g., 'dog', 'cat')",
                    "default": ""
                }
            },
            function=search_pubmed,
            category="search"
        ))

        self.register(ToolDefinition(
            name="detect_mutations",
            description="Analyze genetic variants to detect driver mutations and cancer-related changes. "
                       "Compares tumor vs normal samples if both are provided. "
                       "Variants are automatically provided from previous parse_vcf call if not specified. "
                       "Optional: variants, normal_variants, min_quality.",
            parameters={
                "variants": {
                    "type": "array",
                    "description": "List of variant dictionaries (from parse_vcf output)",
                    "items": {"type": "object"},
                    "default": None
                },
                "normal_variants": {
                    "type": "array",
                    "description": "Optional list of normal sample variants for comparison",
                    "items": {"type": "object"},
                    "default": []
                },
                "min_quality": {
                    "type": "number",
                    "description": "Minimum quality score threshold (default: 20.0)",
                    "default": 20.0
                }
            },
            function=detect_mutations,
            category="genomic"
        ))

        self.register(ToolDefinition(
            name="generate_report",
            description="Generate a comprehensive analysis report combining genomic findings and literature. "
                       "Creates markdown or HTML report with clinical interpretation. "
                       "Mutations and articles are automatically provided from previous detect_mutations and search_literature calls. "
                       "Required: sample_id. Optional: mutations, articles, output_path, format, species.",
            parameters={
                "sample_id": {
                    "type": "string",
                    "description": "Sample identifier for the report"
                },
                "mutations": {
                    "type": "array",
                    "description": "List of detected driver mutations",
                    "items": {"type": "object"},
                    "default": []
                },
                "articles": {
                    "type": "array",
                    "description": "List of relevant literature articles",
                    "items": {"type": "object"},
                    "default": []
                },
                "output_path": {
                    "type": "string",
                    "description": "Path where the report should be saved",
                    "default": ""
                },
                "format": {
                    "type": "string",
                    "description": "Report format",
                    "default": "markdown"
                },
                "species": {
                    "type": "string",
                    "description": "Species for context",
                    "default": "dog"
                }
            },
            function=generate_report,
            category="report"
        ))


# Global tool registry instance
_registry: Optional[ToolRegistry] = None


def get_tool_registry() -> ToolRegistry:
    """Get the global tool registry instance"""
    global _registry
    if _registry is None:
        _registry = ToolRegistry()
    return _registry

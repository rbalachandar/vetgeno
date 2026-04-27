"""
LangChain-based agent for VetGeno using the new create_agent API.
"""

from typing import Dict, Any, Optional
from datetime import datetime

from langchain_openai import ChatOpenAI
from langchain_core.tools import tool
from langchain.agents import create_agent


class LangChainAgent:
    """
    LangChain-based agent for veterinary genomic analysis.

    Uses LangChain's new create_agent API which properly handles
    the OpenAI function calling format used by OpenRouter.
    """

    def __init__(
        self,
        model: Optional[str] = None,
        api_key: Optional[str] = None,
        verbose: bool = True
    ):
        """
        Initialize the LangChain agent.

        Args:
            model: Model name (uses OpenRouter Nemotron by default)
            api_key: OpenRouter API key
            verbose: Print execution details
        """
        import os
        from vetgeno.config import get_settings
        settings = get_settings()

        # Default model
        if model is None:
            model = settings.llm.model

        # Default API key
        if api_key is None:
            api_key = settings.llm.api_key or os.getenv("OPENROUTER_API_KEY", "")

        self.model = model
        self.api_key = api_key
        self.verbose = verbose

        # Create state for auto-populating parameters
        self.state = {
            "variants": None,
            "mutations": None,
            "articles": None
        }

        # Create tools
        self.tools = self._create_tools()

        # Create LLM using ChatOpenAI with OpenRouter base URL
        llm = ChatOpenAI(
            model=model,
            api_key=api_key,
            base_url="https://openrouter.ai/api/v1",
            temperature=0.7
        )

        # Create agent
        self.agent = create_agent(
            model=llm,
            tools=self.tools,
            system_prompt=self._get_system_prompt(),
            debug=verbose
        )

        # Track execution
        self.session_id: Optional[str] = None
        self.user_goal: Optional[str] = None

    def _get_system_prompt(self) -> str:
        """Get the system prompt for the agent"""
        return """You are VetGeno, a veterinary genomic research assistant.

You have access to tools for analyzing genomic data and searching veterinary literature.

WORKFLOW - Follow these steps in order:
1. parse_vcf - to get variants from a VCF file
2. detect_mutations - to find driver mutations (uses variants from step 1 automatically)
3. search_literature - to find relevant research articles
4. generate_report - to create a final report

When you have completed your analysis, provide a comprehensive response to the user.

DISCLAIMER: Always include that this is for research purposes only and requires veterinary professional verification."""

    def _create_tools(self) -> list:
        """Create LangChain tools from our functions"""
        from vetgeno.agent.tool_functions import (
            parse_vcf_file,
            search_pubmed,
            detect_mutations,
            generate_report
        )

        @tool
        def parse_vcf(file_path: str, sample_id: str = "") -> Dict[str, Any]:
            """Parse VCF files to extract genetic variants.

            Args:
                file_path: Path to the VCF file
                sample_id: Optional sample identifier

            Returns:
                Dictionary with variant data
            """
            result = parse_vcf_file(file_path=file_path, sample_id=sample_id)
            if result.get("variants"):
                self.state["variants"] = result["variants"]
            return result

        @tool
        def detect_mutations_tool(quality_threshold: float = 20.0) -> Dict[str, Any]:
            """Analyze variants to find driver mutations.

            Uses variants from the previous parse_vcf call automatically.

            Args:
                quality_threshold: Minimum quality score threshold (default: 20.0)

            Returns:
                Dictionary with detected mutations
            """
            # Use stored variants
            if self.state.get("variants"):
                result = detect_mutations(
                    variants=self.state["variants"],
                    min_quality=quality_threshold
                )
                if result.get("mutations"):
                    self.state["mutations"] = result["mutations"]
                return result
            else:
                return {
                    "error": "No variants available. Please run parse_vcf first.",
                    "driver_mutations": 0,
                    "mutations": []
                }

        @tool
        def search_literature(
            query: str,
            max_results: int = 10,
            species: str = ""
        ) -> Dict[str, Any]:
            """Search PubMed for relevant research articles.

            Args:
                query: Search query (e.g., 'KIT mutation mast cell tumor dog')
                max_results: Maximum number of results (default: 10)
                species: Filter by species (e.g., 'dog', 'cat')

            Returns:
                Dictionary with article data
            """
            result = search_pubmed(
                query=query,
                max_results=max_results,
                species=species
            )
            if result.get("articles"):
                self.state["articles"] = result["articles"]
            return result

        @tool
        def generate_report_tool(
            sample_id: str,
            output_path: str = "",
            format: str = "markdown",
            species: str = "dog"
        ) -> Dict[str, Any]:
            """Generate a comprehensive analysis report.

            Uses mutations and articles from previous steps automatically.

            Args:
                sample_id: Sample identifier for the report
                output_path: Path to save report (default: {sample_id}_report.{format})
                format: Report format (markdown or html)
                species: Species for context

            Returns:
                Dictionary with report information
            """
            # Use stored mutations and articles
            mutations = self.state.get("mutations")
            articles = self.state.get("articles")

            result = generate_report(
                sample_id=sample_id,
                mutations=mutations or [],
                articles=articles or [],
                output_path=output_path,
                format=format,
                species=species
            )
            return result

        return [parse_vcf, detect_mutations_tool, search_literature, generate_report_tool]

    def run(self, user_goal: str, context: Optional[Dict[str, Any]] = None) -> str:
        """
        Run the agent to accomplish a user goal.

        Args:
            user_goal: Natural language description of what the user wants
            context: Optional additional context

        Returns:
            Agent's final response
        """
        # Initialize session tracking
        self.session_id = f"session_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        self.user_goal = user_goal

        if self.verbose:
            print(f"\n{'='*60}")
            print(f"VetGeno Agent - Session: {self.session_id}")
            print(f"User Goal: {user_goal}")
            print(f"{'='*60}\n")

        try:
            # Invoke the agent
            result = self.agent.invoke(
                {"messages": [{"role": "user", "content": user_goal}]}
            )

            # Extract the response from the result
            if isinstance(result, dict):
                messages = result.get("messages", [])
                if messages:
                    # Get the last message which should be the agent's response
                    last_message = messages[-1]
                    if hasattr(last_message, "content"):
                        return last_message.content
                    elif isinstance(last_message, dict):
                        return last_message.get("content", str(last_message))
                    return str(last_message)
            return str(result)

        except Exception as e:
            return f"Error during analysis: {str(e)}"

    def get_execution_summary(self) -> Optional[Dict[str, Any]]:
        """Get summary of current/last execution"""
        if not self.session_id:
            return None

        return {
            "session_id": self.session_id,
            "user_goal": self.user_goal,
            "tools_used": [t.name for t in self.tools]
        }


def create_langchain_agent(**kwargs) -> LangChainAgent:
    """Factory function to create a LangChain agent."""
    return LangChainAgent(**kwargs)

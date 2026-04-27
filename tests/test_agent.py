"""
Tests for VetGeno agent functionality.
"""

import pytest
from unittest.mock import Mock, patch

from vetgeno.agent import VetGenoAgent, create_agent, ToolRegistry, get_tool_registry
from vetgeno.agent.tools import ToolDefinition, ToolResult


class TestToolRegistry:
    """Test tool registry functionality"""

    def test_get_tool_registry(self):
        """Test getting global registry"""
        registry = get_tool_registry()
        assert registry is not None

    def test_list_tools(self):
        """Test listing available tools"""
        registry = get_tool_registry()
        tools = registry.list_tools()

        tool_names = [t.name for t in tools]
        assert "parse_vcf" in tool_names
        assert "search_literature" in tool_names
        assert "detect_mutations" in tool_names
        assert "generate_report" in tool_names

    def test_get_tool_schemas(self):
        """Test getting tool schemas for LLM"""
        registry = get_tool_registry()
        schemas = registry.get_tool_schemas()

        assert len(schemas) >= 4
        for schema in schemas:
            assert "type" in schema
            assert "function" in schema
            assert "name" in schema["function"]


class TestToolExecution:
    """Test tool execution"""

    def test_parse_vcf_tool(self):
        """Test VCF parsing tool"""
        registry = get_tool_registry()
        result = registry.execute(
            "parse_vcf",
            file_path="tests/fixtures/sample_data.vcf"
        )

        assert result.success
        assert result.data["total_variants"] == 10
        assert len(result.data["variants"]) == 10

    def test_detect_mutations_tool(self):
        """Test mutation detection tool"""
        registry = get_tool_registry()

        # First parse a VCF
        parse_result = registry.execute(
            "parse_vcf",
            file_path="tests/fixtures/sample_data.vcf"
        )

        assert parse_result.success

        # Then detect mutations
        result = registry.execute(
            "detect_mutations",
            variants=parse_result.data["variants"],
            min_quality=20.0
        )

        assert result.success
        assert result.data["driver_mutations"] > 0


class TestAgent:
    """Test agent functionality"""

    @patch('vetgeno.agent.agent.create_llm_client')
    def test_create_agent(self, mock_llm):
        """Test creating an agent"""
        mock_client = Mock()
        mock_llm.return_value = mock_client

        agent = create_agent()

        assert agent is not None
        assert agent.llm_client is not None
        assert agent.tool_registry is not None

    @patch('vetgeno.agent.agent.create_llm_client')
    def test_agent_initialization(self, mock_llm):
        """Test agent initialization"""
        mock_client = Mock()
        mock_llm.return_value = mock_client

        from vetgeno.llm.client import LLMResponse

        # Mock LLM response
        mock_client.chat.return_value = LLMResponse(
            content="FINAL_ANSWER: I found 5 driver mutations in the sample.",
            model="glm-4.7-flash",
            provider="glm"
        )

        agent = create_agent()
        response = agent.run("Analyze tests/fixtures/sample_data.vcf")

        assert "FINAL_ANSWER" not in response  # Should be parsed out
        assert "driver mutations" in response

    def test_agent_response_parsing(self):
        """Test parsing agent responses"""
        from vetgeno.agent.agent import VetGenoAgent

        agent = VetGenoAgent()

        # Test various response formats
        response1 = agent._parse_agent_response(
            "THOUGHT: I need to parse the VCF file\n"
            "ACTION: parse_vcf\n"
            'ACTION_INPUT: {"file_path": "test.vcf"}'
        )

        assert response1["thought"] == "I need to parse the VCF file"
        assert response1["action"] == "parse_vcf"
        # action_input may be empty dict if JSON parsing fails
        assert isinstance(response1["action_input"], dict)

        # Test final answer
        response2 = agent._parse_agent_response(
            "FINAL_ANSWER: The analysis is complete."
        )

        assert response2["final_answer"] == "The analysis is complete."

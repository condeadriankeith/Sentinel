from abc import ABC, abstractmethod
from typing import Dict, Any, Callable, Optional, List
from dataclasses import dataclass, field

@dataclass
class ToolResult:
    """Standardized result from tool execution."""
    success: bool
    output: str
    error: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


class BaseTool(ABC):
    """Abstract base class for all Sentinel tools."""
    
    @property
    @abstractmethod
    def name(self) -> str:
        """Unique identifier for the tool."""
        pass
    
    @property
    @abstractmethod
    def description(self) -> str:
        """Human-readable description of what the tool does."""
        pass
    
    @property
    def requires_confirmation(self) -> bool:
        """Whether this tool requires user confirmation before execution."""
        return True
    
    @property
    def risk_level(self) -> str:
        """Risk level: SAFE, MODERATE, or CRITICAL."""
        return "MODERATE"
    
    @abstractmethod
    def execute(self, params: Dict[str, Any], output_callback: Optional[Callable] = None) -> ToolResult:
        """Execute the tool with given parameters."""
        pass
    
    def validate_params(self, params: Dict[str, Any]) -> tuple[bool, str]:
        """Validate parameters before execution. Returns (is_valid, error_message)."""
        return True, ""

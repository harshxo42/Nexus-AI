from typing import Protocol, List, Dict, Any, Optional
from pydantic import BaseModel, Field

class InteractiveElement(BaseModel):
    nexusId: str
    tagName: str
    text: str = ""
    accessibleName: Optional[str] = None
    selector: str
    type: Optional[str] = None
    role: Optional[str] = None
    isInteractive: bool = True
    isVisible: bool = True
    isDisabled: bool = False
    value: Optional[str] = None
    attributes: Dict[str, str] = Field(default_factory=dict)

class BrowserAction(BaseModel):
    actionId: str
    actionType: str  # CLICK, TYPE, SCROLL, SELECT, NAVIGATE, WAIT_FOR_ELEMENT, COMPLETE, FAIL
    targetNexusId: Optional[str] = None
    targetSelector: Optional[str] = None
    inputValue: Optional[str] = None
    timeoutMs: Optional[int] = None
    reasoning: str
    requiresApproval: bool = True
    confidenceScore: float = 0.95
    impactLevel: str = "medium"  # read, low, medium, high

class AgentState(BaseModel):
    sessionId: Optional[str] = None
    userId: Optional[str] = "anonymous"
    goal: str
    url: str
    title: str
    elements: List[InteractiveElement] = Field(default_factory=list)
    stepHistory: List[Dict[str, Any]] = Field(default_factory=list)
    currentStep: int = 1
    maxSteps: int = 10
    status: str = "PLANNING"
    decisionEngine: Optional[str] = None

class DecisionEngine(Protocol):
    """Abstract interface for Nexus AI Decision Engines (Gemini, Jev, Mock)."""
    
    def decide_next_action(self, state: AgentState) -> BrowserAction:
        """Evaluates browser state and determines the next optimal action."""
        ...

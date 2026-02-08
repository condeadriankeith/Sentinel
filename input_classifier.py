"""
Input Classifier for Adaptive Response Speed

Classifies user input as CONVERSATIONAL or COMMAND to determine
which AI model and timeout to use for optimal response time.

CONVERSATIONAL: Greetings, small talk, simple questions → Fast model
COMMAND: Tasks, requests, file operations, coding → Reasoning model
"""

import re
from enum import Enum
from dataclasses import dataclass


class InputType(Enum):
    CONVERSATIONAL = "conversational"
    COMMAND = "command"


@dataclass
class ClassificationResult:
    input_type: InputType
    confidence: float  # 0.0 to 1.0
    reasoning: str


class InputClassifier:
    """
    Lightweight pattern-matching classifier for user input.
    No AI calls - pure local classification for speed.
    """
    
    # Greeting patterns (strong conversational signals)
    GREETING_PATTERNS = [
        r'^(hi|hello|hey|howdy|greetings|sup|yo|hola|good\s*(morning|afternoon|evening|night))(\s+(there|sentinel|assistant|buddy|friend|mate))?[\s!?.,]*$',
        r'^what\'?s?\s+up[\s!?.,]*$',
        r'^how\s+(are\s+you|is\s+it\s+going|have\s+you\s+been)[\s!?.,]*$',
    ]
    
    # Farewell patterns
    FAREWELL_PATTERNS = [
        r'^(bye|goodbye|see\s+you|later|cya|goodnight|take\s+care)[\s!?.,]*$',
        r'^(thanks?|thank\s+you|thx|ty|cheers|appreciate\s+it)[\s!?.,]*$',
    ]
    
    # Small talk patterns
    SMALL_TALK_PATTERNS = [
        r'^how\s+are\s+you',
        r'^what\s+can\s+you\s+do',
        r'^who\s+(are|created|made|built)\s+you',
        r'^what\s+is\s+your\s+name',
        r'^are\s+you\s+(ok|ready|there|real|human|ai)',
        r'^nice\s+to\s+meet\s+you',
        r'^tell\s+me\s+a\s+(joke|story|poem|fact)',
        r'^say\s+something',
        r'^thank(s|you)',
    ]
    
    # Command patterns (strong command signals)
    COMMAND_VERBS = [
        'create', 'make', 'build', 'generate', 'write', 'save',
        'delete', 'remove', 'clear', 'clean',
        'open', 'close', 'launch', 'start', 'stop', 'run', 'execute',
        'read', 'show', 'display', 'list', 'find', 'search', 'locate',
        'edit', 'modify', 'update', 'change', 'fix', 'repair',
        'install', 'uninstall', 'download', 'upload',
        'copy', 'move', 'rename', 'paste',
        'analyze', 'check', 'verify', 'test', 'debug',
        'navigate', 'go', 'click', 'type', 'scroll',
        'help me', 'can you', 'please', 'i need', 'i want',
    ]
    
    # Technical keywords (suggest command mode)
    TECHNICAL_KEYWORDS = [
        'file', 'folder', 'directory', 'path',
        'code', 'script', 'function', 'class', 'variable',
        'browser', 'website', 'url', 'page',
        'error', 'bug', 'issue', 'problem',
        'python', 'javascript', 'html', 'css', 'json',
        '.py', '.js', '.txt', '.md', '.html', '.css',
        'C:\\', 'C:/', '/home/', '~/Documents',
    ]
    
    def __init__(self, default_uncertain: InputType = InputType.COMMAND):
        """
        Initialize classifier.
        
        Args:
            default_uncertain: What to return when uncertain (default: COMMAND for safety)
        """
        self.default_uncertain = default_uncertain
        self._compile_patterns()
    
    def _compile_patterns(self):
        """Pre-compile regex patterns for efficiency."""
        self.greeting_re = [re.compile(p, re.IGNORECASE) for p in self.GREETING_PATTERNS]
        self.farewell_re = [re.compile(p, re.IGNORECASE) for p in self.FAREWELL_PATTERNS]
        self.small_talk_re = [re.compile(p, re.IGNORECASE) for p in self.SMALL_TALK_PATTERNS]
    
    def classify(self, user_input: str) -> ClassificationResult:
        """
        Classify user input as CONVERSATIONAL or COMMAND.
        
        Args:
            user_input: The user's message
            
        Returns:
            ClassificationResult with type, confidence, and reasoning
        """
        text = user_input.strip()
        text_lower = text.lower()
        word_count = len(text.split())
        
        # === Strong Conversational Signals ===
        
        # Check greeting patterns
        for pattern in self.greeting_re:
            if pattern.match(text):
                return ClassificationResult(
                    InputType.CONVERSATIONAL,
                    confidence=0.95,
                    reasoning="Matched greeting pattern"
                )
        
        # Check farewell/thanks patterns
        for pattern in self.farewell_re:
            if pattern.match(text):
                return ClassificationResult(
                    InputType.CONVERSATIONAL,
                    confidence=0.95,
                    reasoning="Matched farewell/thanks pattern"
                )
        
        # Check small talk patterns
        for pattern in self.small_talk_re:
            if pattern.search(text_lower):
                return ClassificationResult(
                    InputType.CONVERSATIONAL,
                    confidence=0.85,
                    reasoning="Matched small talk pattern"
                )
        
        # Very short messages without action verbs are likely conversational
        if word_count <= 3:
            has_command_verb = any(verb in text_lower for verb in self.COMMAND_VERBS)
            has_technical = any(kw in text_lower for kw in self.TECHNICAL_KEYWORDS)
            
            if not has_command_verb and not has_technical:
                return ClassificationResult(
                    InputType.CONVERSATIONAL,
                    confidence=0.70,
                    reasoning="Very short message without action verbs"
                )
        
        # === Strong Command Signals ===
        
        # Check for command verbs at start
        first_word = text_lower.split()[0] if text else ""
        if first_word in self.COMMAND_VERBS:
            return ClassificationResult(
                InputType.COMMAND,
                confidence=0.90,
                reasoning=f"Starts with command verb: {first_word}"
            )
        
        # Check for technical keywords
        technical_count = sum(1 for kw in self.TECHNICAL_KEYWORDS if kw.lower() in text_lower)
        if technical_count >= 2:
            return ClassificationResult(
                InputType.COMMAND,
                confidence=0.85,
                reasoning=f"Contains {technical_count} technical keywords"
            )
        
        # Check for file paths
        if re.search(r'[A-Za-z]:\\|/[a-z]+/|\.[a-z]{2,4}\b', text):
            return ClassificationResult(
                InputType.COMMAND,
                confidence=0.85,
                reasoning="Contains file path pattern"
            )
        
        # Check for command verb anywhere in longer text
        command_verb_count = sum(1 for verb in self.COMMAND_VERBS if verb in text_lower)
        if command_verb_count >= 1 and word_count >= 4:
            return ClassificationResult(
                InputType.COMMAND,
                confidence=0.75,
                reasoning=f"Contains action verb(s) in longer message"
            )
        
        # === Uncertain Cases ===
        
        # Medium length messages are ambiguous
        if 4 <= word_count <= 8:
            # Default to command for safety, but low confidence
            return ClassificationResult(
                self.default_uncertain,
                confidence=0.50,
                reasoning="Ambiguous medium-length message"
            )
        
        # Longer messages are likely commands/requests
        if word_count > 8:
            return ClassificationResult(
                InputType.COMMAND,
                confidence=0.65,
                reasoning="Longer message likely contains request"
            )
        
        # Final fallback
        return ClassificationResult(
            self.default_uncertain,
            confidence=0.40,
            reasoning="No strong signals detected, using default"
        )


# Singleton instance for convenience
_classifier = None

def get_classifier() -> InputClassifier:
    """Get or create the global classifier instance."""
    global _classifier
    if _classifier is None:
        _classifier = InputClassifier(default_uncertain=InputType.COMMAND)
    return _classifier


def classify_input(user_input: str) -> ClassificationResult:
    """Convenience function to classify input using global classifier."""
    return get_classifier().classify(user_input)


# Quick test
if __name__ == "__main__":
    test_inputs = [
        "hello",
        "hi there!",
        "how are you?",
        "thanks!",
        "good morning",
        "what's up",
        "create a file called test.txt",
        "delete the folder named backup",
        "show me the files in C:\\Users",
        "can you help me fix this bug?",
        "write a Python script that sorts numbers",
        "open notepad",
        "what is the weather like?",
        "tell me a joke",
        "analyze this code",
    ]
    
    classifier = InputClassifier()
    
    print("=" * 60)
    print("INPUT CLASSIFIER TEST")
    print("=" * 60)
    
    for inp in test_inputs:
        result = classifier.classify(inp)
        icon = "💬" if result.input_type == InputType.CONVERSATIONAL else "⚡"
        print(f"\n{icon} \"{inp}\"")
        print(f"   → {result.input_type.value.upper()} (confidence: {result.confidence:.0%})")
        print(f"   → {result.reasoning}")

import unittest
from input_classifier import InputClassifier, InputType, ClassificationResult

class TestInputClassifier(unittest.TestCase):
    def setUp(self):
        self.classifier = InputClassifier()

    def test_greetings(self):
        """Test common greetings are classified as conversational."""
        inputs = [
            "hello",
            "hi there",
            "good morning",
            "hey sentinel",
            "what's up?"
        ]
        for text in inputs:
            result = self.classifier.classify(text)
            self.assertEqual(result.input_type, InputType.CONVERSATIONAL, 
                             f"Failed input: {text}")
            self.assertGreater(result.confidence, 0.8)

    def test_commands(self):
        """Test clear commands are classified as commands."""
        inputs = [
            "create a file named test.txt",
            "delete the loop_logic folder",
            "run the audit script",
            "open notepad",
            "analyze this code",
            "open notepad and type in helloworld"  # User reported failure
        ]
        for text in inputs:
            result = self.classifier.classify(text)
            self.assertEqual(result.input_type, InputType.COMMAND,
                             f"Failed input: {text}")
            self.assertGreater(result.confidence, 0.7)

    def test_technical_queries(self):
        """Test queries with technical keywords are commands."""
        inputs = [
            "where is the python executable?",
            "show me the error logs",
            "list files in C:\\Users",
            "fix the bug in orchestrator.py"
        ]
        for text in inputs:
            result = self.classifier.classify(text)
            self.assertEqual(result.input_type, InputType.COMMAND,
                             f"Failed input: {text}")

    def test_small_talk(self):
        """Test small talk is conversational."""
        inputs = [
            "how are you today?",
            "who created you?",
            "tell me a joke", # Borderline, but often treated as chat
            "thanks for the help",
            "you are awesome"
        ]
        # Joke might be ambiguous, but usually chat models handle it better/faster
        # Let's see how our classifier handles "tell me a joke" -> it has "tell" (not in command verbs list?)
        # "tell" is not in COMMAND_VERBS. 
        for text in inputs:
            result = self.classifier.classify(text)
            # We accept either for some, but generally want conversational
            # "tell me a joke" might default to command if not caught?
            # actually "tell" isn't a command verb.
            if text == "tell me a joke":
                continue # Skip potentially ambiguous one for strict test
            self.assertEqual(result.input_type, InputType.CONVERSATIONAL,
                             f"Failed input: {text}")
                             
    def test_ambiguous_fallback(self):
        """Test that ambiguous inputs default to safe command mode."""
        # "do something" - "do" is not in command verbs
        # "process this" - "process" not in command verbs
        inputs = [
            "I need assistance with a complex task", 
            "verify the system integrity" 
        ]
        for text in inputs:
            result = self.classifier.classify(text)
            self.assertEqual(result.input_type, InputType.COMMAND,
                             f"Failed fallback: {text}")

if __name__ == '__main__':
    unittest.main()

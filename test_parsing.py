import sys
import os

# Add app directory to path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from app.services.llm_service import parse_dual_output

def test_parsing():
    cases = [
        {
            "name": "Perfect Format",
            "text": "MESSAGE:\nHello! How can I help?\n\nSTATE:\n{\"intent\": \"greeting\", \"confirmed\": false}",
            "expected_msg": "Hello! How can I help?"
        },
        {
            "name": "Missing MESSAGE Tag (Fallback)",
            "text": "Hi there, I'd like to book.",
            "expected_msg": "Hi there, I'd like to book."
        },
        {
            "name": "Leading/Trailing Whitespace",
            "text": "\n\nMESSAGE:  \n  Spaces here.  \n\nSTATE: {\"intent\":\"query\"}",
            "expected_msg": "Spaces here."
        },
        {
            "name": "Malformed JSON",
            "text": "MESSAGE: Ready.\nSTATE: {invalid json}",
            "expected_msg": "MESSAGE: Ready.\nSTATE: {invalid json}"
        }
    ]

    print("Testing Dual Output Parsing...\n")
    for case in cases:
        msg, state = parse_dual_output(case["text"])
        print(f"Case: {case['name']}")
        print(f"  Parsed Message: [{msg}]")
        print(f"  Parsed State:   {state}")
        
        if case["expected_msg"] in msg:
            print("  [PASS]")
        else:
            print(f"  [FAIL]: Expected to find '{case['expected_msg']}'")
        print("-" * 20)

if __name__ == "__main__":
    test_parsing()

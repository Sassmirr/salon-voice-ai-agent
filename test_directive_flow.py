"""
Integration test: simulates a full booking conversation
through pre_extract -> compute_directive -> handle_state_update pipeline.

Tests that the backend-driven flow is correct WITHOUT needing the LLM.
"""
import sys, os
sys.path.insert(0, os.path.dirname(__file__))

from app.services.session_service import get_session, _empty_session, sessions
from app.services.conversation_service import pre_extract, compute_directive


def reset(phone):
    sessions[phone] = _empty_session(phone)
    return sessions[phone]


def test_full_booking_flow():
    phone = "test_user_001"
    
    print("=" * 60)
    print("TEST: Full booking flow (returning customer)")
    print("=" * 60)
    
    # Simulate returning customer (DB lookup sets name)
    session = reset(phone)
    session["name"] = "samir"
    session["db_customer_name"] = "samir"
    
    # Turn 1: "hello"
    pre_extract("hello", session)
    d = compute_directive(session)
    print(f"\nTurn 1: 'hello'")
    print(f"  State: svc={session.get('service')}, date={session.get('date')}, time={session.get('time')}, name={session.get('name')}")
    print(f"  Directive: {d}")
    assert "Welcome back" in d and "samir" in d, f"FAIL: Expected greeting with name, got: {d}"
    assert "service" in d.lower(), f"FAIL: Should ask for service"
    print("  [PASS]")
    
    # Turn 2: "I want a haircut tomorrow at 3pm"
    pre_extract("I want a haircut tomorrow at 3pm", session)
    d = compute_directive(session)
    print(f"\nTurn 2: 'I want a haircut tomorrow at 3pm'")
    print(f"  State: svc={session.get('service')}, date={session.get('date')}, time={session.get('time')}, name={session.get('name')}")
    print(f"  Directive: {d}")
    assert session.get("service") == "haircut", f"FAIL: service should be haircut, got {session.get('service')}"
    assert session.get("date") is not None, f"FAIL: date should be set"
    assert session.get("time") is not None, f"FAIL: time should be set"
    assert "Confirm" in d or "confirm" in d, f"FAIL: Should ask for confirmation, got: {d}"
    print("  [PASS]")
    
    # Turn 3: "yes"
    pre_extract("yes", session)
    d = compute_directive(session)
    print(f"\nTurn 3: 'yes'")
    print(f"  State: svc={session.get('service')}, date={session.get('date')}, time={session.get('time')}, name={session.get('name')}, confirmed={session.get('confirmed')}")
    print(f"  Directive: {d}")
    assert session.get("confirmed") == True, f"FAIL: confirmed should be True"
    assert "booked" in d.lower() or "all set" in d.lower(), f"FAIL: Should confirm booking, got: {d}"
    print("  [PASS]")


def test_new_customer_flow():
    phone = "test_user_002"
    
    print("\n" + "=" * 60)
    print("TEST: New customer flow (no name in DB)")
    print("=" * 60)
    
    session = reset(phone)
    
    # Turn 1: "hi i want a facial"
    pre_extract("hi i want a facial", session)
    d = compute_directive(session)
    print(f"\nTurn 1: 'hi i want a facial'")
    print(f"  State: svc={session.get('service')}, name={session.get('name')}")
    print(f"  Directive: {d}")
    assert session.get("service") == "facial", f"FAIL: service should be facial"
    assert "date" in d.lower() or "when" in d.lower(), f"FAIL: Should ask for date"
    print("  [PASS]")
    
    # Turn 2: "tomorrow 5pm"
    pre_extract("tomorrow 5pm", session)
    d = compute_directive(session)
    print(f"\nTurn 2: 'tomorrow 5pm'")
    print(f"  State: date={session.get('date')}, time={session.get('time')}, name={session.get('name')}")
    print(f"  Directive: {d}")
    assert session.get("date") is not None, "FAIL: date should be set"
    assert session.get("time") is not None, "FAIL: time should be set"
    assert "name" in d.lower(), f"FAIL: Should ask for name, got: {d}"
    print("  [PASS]")
    
    # Turn 3: "my name is rahul"
    # pre_extract doesn't handle name - LLM will
    pre_extract("my name is rahul", session)
    d = compute_directive(session)
    print(f"\nTurn 3: 'my name is rahul'")
    print(f"  State: name={session.get('name')}")
    print(f"  Directive: {d}")
    # Name extraction is LLM's job, so directive should still ask for name
    assert "name" in d.lower(), f"FAIL: Should still ask for name (pre_extract doesn't handle names)"
    print("  [PASS] (name will be extracted by LLM)")


def test_fuzzy_service_match():
    phone = "test_user_003"
    
    print("\n" + "=" * 60)
    print("TEST: Fuzzy service matching")
    print("=" * 60)
    
    cases = [
        ("headcut", "haircut"),
        ("I want a cut", "haircut"),
        ("facials please", "facial"),
        ("spa treatment", "hair spa"),
    ]
    
    for text, expected in cases:
        session = reset(phone)
        pre_extract(text, session)
        result = session.get("service")
        status = "PASS" if result == expected else "FAIL"
        print(f"  '{text}' -> {result} (expected: {expected}) [{status}]")


def test_greeting_preserves_flow():
    phone = "test_user_004"
    
    print("\n" + "=" * 60)
    print("TEST: Greeting does not reset booking state")
    print("=" * 60)
    
    session = reset(phone)
    session["service"] = "haircut"
    session["name"] = "samir"
    
    pre_extract("hello", session)
    d = compute_directive(session)
    print(f"  State after 'hello': svc={session.get('service')}")
    print(f"  Directive: {d}")
    assert session.get("service") == "haircut", "FAIL: greeting reset service!"
    assert "date" in d.lower() or "when" in d.lower(), f"FAIL: Should continue asking for date"
    print("  [PASS]")


def test_confirmation_only_when_complete():
    phone = "test_user_005"
    
    print("\n" + "=" * 60)
    print("TEST: 'yes' does NOT confirm when fields are missing")
    print("=" * 60)
    
    session = reset(phone)
    session["service"] = "haircut"
    # date and time and name are missing
    
    pre_extract("yes", session)
    assert not session.get("confirmed"), "FAIL: confirmed should be False when fields are missing"
    print("  [PASS] confirmed remains False with missing fields")


if __name__ == "__main__":
    test_full_booking_flow()
    test_new_customer_flow()
    test_fuzzy_service_match()
    test_greeting_preserves_flow()
    test_confirmation_only_when_complete()
    print("\n" + "=" * 60)
    print("ALL TESTS COMPLETE")
    print("=" * 60)

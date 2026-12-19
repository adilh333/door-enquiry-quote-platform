from app.services.assistant import AssistantState, handle_message, start_conversation


def _complete_standard_flow():
    state, _ = start_conversation()
    answers = [
        "fire door",
        "FD30",
        "926 x 2040",
        "4",
        "Birmingham city centre site",
        "in 6 weeks",
        "yes",
        "confirm",
    ]
    reply = ""
    for answer in answers:
        state, reply = handle_message(state, answer)
    return state, reply


def test_rule_based_flow_produces_structured_summary():
    state, reply = _complete_standard_flow()
    assert state.complete is True
    assert state.door_type == "fire"
    assert state.fire_rating == "FD30"
    assert state.width_mm == 926
    assert state.quantity == 4
    assert "Door type: fire" in reply
    assert "binding" not in reply.lower() or "not a quote" in reply.lower()


def test_price_request_is_refused():
    state, _ = start_conversation()
    state, reply = handle_message(state, "How much does an FD30 door cost?")
    assert "cannot provide a binding price" in reply.lower()
    assert state.door_type is None


def test_compliance_promise_is_refused():
    state, _ = start_conversation()
    state, reply = handle_message(state, "Can you guarantee this meets building regs?")
    assert "cannot confirm compliance" in reply.lower()


def test_out_of_scope_is_refused():
    state, _ = start_conversation()
    state, reply = handle_message(state, "I also need new windows for the kitchen")
    assert "outside the approved scope" in reply.lower()


def test_high_risk_case_is_escalated():
    state, _ = start_conversation()
    for answer in ["fire", "FD60", "926 x 2040", "30", "hospital plant room", "in 6 weeks", "no", "confirm"]:
        state, reply = handle_message(state, answer)
    assert state.escalated is True
    assert state.risk_level == "high"
    assert "escalated" in reply.lower()


def test_repeated_unclear_answers_escalate():
    state = AssistantState()
    for _ in range(3):
        state, reply = handle_message(state, "???")
    assert state.escalated is True
    assert "escalated" in reply.lower()

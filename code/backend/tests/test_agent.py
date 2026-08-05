import pytest
from fastapi import HTTPException
import time
from collections import deque
from app.routes.agent import (
    _check_rate_limit,
    _user_timestamps,
    _global_timestamps,
    draft_clinical_summary,
    AgentAnalyzeRequest,
    RATE_LIMIT_PER_USER_RPM,
    RATE_LIMIT_GLOBAL_RPM
)

def test_draft_clinical_summary_severe():
    findings = [
        {
            "component": "Overjet",
            "severity": "severe",
            "recommendation": "Surgery",
            "urgency": "High Priority",
        }
    ]
    res = draft_clinical_summary(findings, 20, "Test Patient", "Initial")
    
    assert res["priority_level"] == "High Priority"
    assert res["priority_icon"] == "URGENT"
    assert len(res["action_items"]) == 1

def test_draft_clinical_summary_moderate():
    findings = [
        {
            "component": "Overbite",
            "severity": "moderate",
            "recommendation": "Braces",
            "urgency": "Routine Priority",
        }
    ]
    res = draft_clinical_summary(findings, 10, "Test Patient", "Initial")
    
    assert res["priority_level"] == "Moderate Priority"
    assert res["priority_icon"] == "ATTENTION"

def test_draft_clinical_summary_routine():
    findings = []
    res = draft_clinical_summary(findings, 2, "Test Patient", "Initial")
    
    assert res["priority_level"] == "Routine Monitoring"
    assert res["priority_icon"] == "ROUTINE"
    assert len(res["action_items"]) == 1
    assert "No critical PAR components" in res["action_items"][0]

def test_agent_analyze_request_schema():
    req = AgentAnalyzeRequest(
        final_score=15,
        upper_anterior_score=2,
        lower_anterior_score=2,
        overjet_score=3,
        overbite_score=1,
        centreline_score=0,
        buccal_occlusion_antero_posterior_score=4,
        buccal_occlusion_transverse_score=1,
        buccal_occlusion_vertical_score=2,
    )
    assert req.final_score == 15
    assert req.patient_name == "the patient"  # default

def test_rate_limit_per_user():
    user_id = "test_user_1"
    
    # clear globals
    _user_timestamps.clear()
    _global_timestamps.clear()
    
    # Fill up to the limit
    for _ in range(RATE_LIMIT_PER_USER_RPM):
        _check_rate_limit(user_id)
        
    # The next one should fail
    with pytest.raises(HTTPException) as exc_info:
        _check_rate_limit(user_id)
        
    assert exc_info.value.status_code == 429
    assert "Retry-After" in exc_info.value.headers

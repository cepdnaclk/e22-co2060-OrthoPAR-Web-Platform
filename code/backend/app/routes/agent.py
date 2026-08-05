"""
agent.py — OrthoPAR Clinical AI Agent

Implements a real AI Agent (Google Gemini) with tool use for analyzing
PAR Index scores. The agent decides which tools to call, in what order,
based on the clinical data it receives — demonstrating genuine reasoning,
multi-step decision-making, and planning.

Agent Tool Loop:
  1. identify_critical_components(scores) -> flags sub-scores exceeding thresholds
  2. lookup_treatment_guidance(component, severity) -> retrieves clinical guidance
  3. draft_clinical_summary(findings) -> synthesizes final prioritized report

This qualifies as an AI Agent (not a chatbot) because:
- The LLM autonomously decides WHICH tools to call and in WHAT ORDER
- It uses tool outputs to inform subsequent tool calls (multi-step reasoning)
- It synthesizes cross-component findings into a final prioritized plan
"""

import os
import json
import time
import logging
from collections import deque
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from typing import Optional
from google import genai
from google.genai import types, errors
import models, auth, config
from sqlalchemy.orm import Session
from database import get_db

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/agent", tags=["AI Agent"])


# ---------------------------------------------------------------------------
# Rate Limiting (protects free-tier Gemini API quotas)
#
# Free-tier limits for gemini-3.5-flash:
#   - 50 RPM  (requests per minute)
#   - 50,000 TPM (tokens per minute)
#   - 5 RPD   (requests per day) on the very first free tier
#
# We enforce much stricter limits to be safe in a shared demo environment:
#   - 3 requests / user / 60 s  (per-user sliding window)
#   - 10 requests / all users / 60 s  (global sliding window)
# ---------------------------------------------------------------------------

RATE_LIMIT_PER_USER_RPM = int(os.getenv("AGENT_USER_RPM", "3"))   # per-user cap
RATE_LIMIT_GLOBAL_RPM   = int(os.getenv("AGENT_GLOBAL_RPM", "10")) # global cap
_WINDOW_SECONDS = 60

# Sliding-window stores: user_id -> deque of UNIX timestamps
# Note: In-memory state is per-process. For multi-worker deployments,
# this should be migrated to a centralized store like Redis.
_user_timestamps: dict[str, deque] = {}
_global_timestamps: deque = deque()


def _check_rate_limit(user_id: str) -> None:
    """
    Raises HTTP 429 if either the per-user or global RPM is exceeded.
    Uses a sliding 60-second window; entries older than the window are discarded.
    """
    now = time.monotonic()
    cutoff = now - _WINDOW_SECONDS

    # ── Global window ──────────────────────────────────────────────────────
    while _global_timestamps and _global_timestamps[0] < cutoff:
        _global_timestamps.popleft()
    if len(_global_timestamps) >= RATE_LIMIT_GLOBAL_RPM:
        retry_after = int(_WINDOW_SECONDS - (now - _global_timestamps[0])) + 1
        raise HTTPException(
            status_code=429,
            detail=(
                f"Global agent rate limit reached ({RATE_LIMIT_GLOBAL_RPM} req/min). "
                f"Please wait {retry_after}s before retrying."
            ),
            headers={"Retry-After": str(retry_after)},
        )

    # ── Per-user window ────────────────────────────────────────────────────
    key = str(user_id)
    if key not in _user_timestamps:
        _user_timestamps[key] = deque()
    user_q = _user_timestamps[key]
    while user_q and user_q[0] < cutoff:
        user_q.popleft()
    if len(user_q) >= RATE_LIMIT_PER_USER_RPM:
        retry_after = int(_WINDOW_SECONDS - (now - user_q[0])) + 1
        raise HTTPException(
            status_code=429,
            detail=(
                f"Agent rate limit: max {RATE_LIMIT_PER_USER_RPM} analyses per minute per user. "
                f"Please wait {retry_after}s before retrying."
            ),
            headers={"Retry-After": str(retry_after)},
        )

    # ── Record this request ────────────────────────────────────────────────
    _global_timestamps.append(now)
    user_q.append(now)



# ---------------------------------------------------------------------------
# Request / Response schemas
# ---------------------------------------------------------------------------

class AgentAnalyzeRequest(BaseModel):
    final_score: int
    upper_anterior_score: int
    lower_anterior_score: int
    overjet_score: int
    overbite_score: int
    centreline_score: int
    buccal_occlusion_antero_posterior_score: int
    buccal_occlusion_transverse_score: int
    buccal_occlusion_vertical_score: int
    patient_name: Optional[str] = "the patient"
    visit_status: Optional[str] = "Unknown"
    model_version: Optional[str] = "v1.0.0"


class AgentAnalyzeResponse(BaseModel):
    reasoning_steps: list[dict]
    final_summary: str
    critical_components: list[str]
    priority_level: str
    agent_model: str


# ---------------------------------------------------------------------------
# Clinical Knowledge Base (hardcoded — demo-ready, real logic)
# ---------------------------------------------------------------------------

CLINICAL_THRESHOLDS = {
    "upper_anterior_score":                    {"moderate": 2, "severe": 4},
    "lower_anterior_score":                    {"moderate": 2, "severe": 4},
    "overjet_score":                           {"moderate": 2, "severe": 4},
    "overbite_score":                          {"moderate": 2, "severe": 3},
    "centreline_score":                        {"moderate": 1, "severe": 2},
    "buccal_occlusion_antero_posterior_score": {"moderate": 1, "severe": 2},
    "buccal_occlusion_transverse_score":       {"moderate": 1, "severe": 2},
    "buccal_occlusion_vertical_score":         {"moderate": 1, "severe": 2},
}

COMPONENT_LABELS = {
    "upper_anterior_score":                    "Upper Anterior Segment",
    "lower_anterior_score":                    "Lower Anterior Segment",
    "overjet_score":                           "Overjet",
    "overbite_score":                          "Overbite",
    "centreline_score":                        "Centreline Deviation",
    "buccal_occlusion_antero_posterior_score": "Buccal Occlusion (A-P)",
    "buccal_occlusion_transverse_score":       "Buccal Occlusion (Transverse)",
    "buccal_occlusion_vertical_score":         "Buccal Occlusion (Vertical)",
}

TREATMENT_GUIDANCE = {
    "Upper Anterior Segment": {
        "moderate": {
            "summary": "Moderate upper anterior crowding or spacing detected.",
            "recommendation": "Consider fixed appliance therapy targeting the upper labial segment. Pre-treatment alignment via arch expansion or interproximal reduction (IPR) may be indicated.",
            "monitoring": "Re-assess at 3-month intervals. Take upper arch photographs and study models.",
            "urgency": "Elective — schedule within 2 months.",
        },
        "severe": {
            "summary": "Severe upper anterior irregularity — significant crowding or displacement.",
            "recommendation": "Fixed multi-bracket appliance therapy is strongly indicated. Evaluate extraction requirements (e.g., upper premolars). OPG and lateral cephalometric radiograph recommended prior to treatment planning.",
            "monitoring": "Monthly clinical reviews during active alignment phase.",
            "urgency": "Priority — initiate treatment planning immediately.",
        },
    },
    "Lower Anterior Segment": {
        "moderate": {
            "summary": "Moderate lower anterior crowding or irregularity.",
            "recommendation": "Lower fixed appliance with possible interproximal reduction. Assess lower arch length discrepancy. Lower incisor position relative to A-Po line should be evaluated.",
            "monitoring": "3-month review with photographic records.",
            "urgency": "Elective — schedule within 2 months.",
        },
        "severe": {
            "summary": "Severe lower anterior segment irregularity.",
            "recommendation": "Lower fixed appliance therapy mandatory. Extraction of lower premolars may be required. CBCT may be indicated to assess root proximity in crowded lower anteriors.",
            "monitoring": "Monthly clinical reviews; monitor periodontal status closely.",
            "urgency": "Priority — initiate treatment within 4 weeks.",
        },
    },
    "Overjet": {
        "moderate": {
            "summary": "Clinically significant overjet — incisal relationship requires attention.",
            "recommendation": "Evaluate skeletal contribution (ANB angle). For dentoalveolar overjet: upper incisor retraction via fixed appliance. Consider growth modification if patient is in active growth phase.",
            "monitoring": "Assess lip competence, nasal airway, and digit-sucking habits.",
            "urgency": "Moderate priority — plan treatment within 6 weeks.",
        },
        "severe": {
            "summary": "Severe overjet — increased risk of incisal trauma; significant aesthetic concern.",
            "recommendation": "Immediate consultation for orthopedic/orthodontic intervention. Skeletal Class II: consider Twin Block or Herbst appliance in growing patients; orthognathic surgery evaluation for adults.",
            "monitoring": "Trauma risk counseling. Mouthguard recommended for sports.",
            "urgency": "High Priority — refer for specialist consultation immediately.",
        },
    },
    "Overbite": {
        "moderate": {
            "summary": "Increased or reduced overbite detected.",
            "recommendation": "For deep bite: intrude lower incisors or extrude posterior segments using fixed appliance with posterior bite blocks. For open bite: evaluate tongue posture, airway, and skeletal pattern.",
            "monitoring": "Assess TMJ function and signs of occlusal wear.",
            "urgency": "Moderate priority — plan within 6 weeks.",
        },
        "severe": {
            "summary": "Severe overbite abnormality — may impact periodontal and TMJ health.",
            "recommendation": "Multidisciplinary assessment required (orthodontics + restorative + possibly surgery). Orthognathic evaluation for skeletal open or deep bite in adult non-growing patients.",
            "monitoring": "Immediate bite assessment to prevent further trauma to palatal mucosa or lower incisors.",
            "urgency": "High Priority — refer within 2 weeks.",
        },
    },
    "Centreline Deviation": {
        "moderate": {
            "summary": "Midline discrepancy detected between upper and lower dental arches.",
            "recommendation": "Evaluate skeletal vs. dental midline discrepancy. Asymmetric extractions or arch mechanics (cross elastics) may be indicated. Assess mandibular shift on closure.",
            "monitoring": "Facial photographs and study models for baseline records.",
            "urgency": "Routine — address within treatment planning.",
        },
        "severe": {
            "summary": "Significant centreline deviation — likely skeletal component.",
            "recommendation": "Orthognathic surgery evaluation (Le Fort I + bilateral sagittal split osteotomy) for severe skeletal asymmetry. Pre-surgical orthodontics required.",
            "monitoring": "3D imaging (CBCT) recommended to assess condylar morphology and skeletal asymmetry.",
            "urgency": "Priority — multi-disciplinary team (MDT) referral.",
        },
    },
    "Buccal Occlusion (A-P)": {
        "moderate": {
            "summary": "Antero-posterior buccal segment discrepancy — Class II or III molar/canine relationship.",
            "recommendation": "Class II: intermaxillary elastics, headgear, or functional appliance in growing patients. Class III: protraction facemask or surgical evaluation.",
            "monitoring": "Monitor growth trajectory with cephalometric records.",
            "urgency": "Moderate — plan within 6 weeks.",
        },
        "severe": {
            "summary": "Severe A-P buccal occlusal discrepancy.",
            "recommendation": "Surgical-orthodontic treatment planning for skeletally mature patients. Growth modification for patients in active growth. Extraction pattern to be determined by skeletal pattern.",
            "monitoring": "Growth prediction records (hand-wrist radiograph or cephalometric superimposition).",
            "urgency": "High Priority — specialist referral required.",
        },
    },
    "Buccal Occlusion (Transverse)": {
        "moderate": {
            "summary": "Transverse buccal segment discrepancy — possible crossbite.",
            "recommendation": "Unilateral crossbite with mandibular shift: expand upper arch with removable or fixed expander. Bilateral crossbite: rapid maxillary expansion (RME) or slow maxillary expansion.",
            "monitoring": "Check for mandibular shift on closure; periodontal health of crossed-bite teeth.",
            "urgency": "Moderate — schedule expansion treatment within 6 weeks.",
        },
        "severe": {
            "summary": "Severe transverse discrepancy.",
            "recommendation": "Surgically-assisted rapid palatal expansion (SARPE) for adult patients with fused mid-palatal suture. Fixed expansion appliance for growing patients with documented suture opening.",
            "monitoring": "Post-expansion radiograph to confirm suture opening.",
            "urgency": "Priority — refer for orthopedic consultation.",
        },
    },
    "Buccal Occlusion (Vertical)": {
        "moderate": {
            "summary": "Vertical buccal occlusal irregularity — possible infraocclusion or supraocclusion.",
            "recommendation": "Evaluate eruption status of posterior teeth. Molar intrusion mechanics if posterior open bite. Check for ankylosis in infraoccluded teeth (percussion test, radiograph).",
            "monitoring": "Radiographic assessment of posterior teeth at risk.",
            "urgency": "Moderate — assess within 4 weeks.",
        },
        "severe": {
            "summary": "Severe vertical buccal discrepancy.",
            "recommendation": "Surgical correction of ankylosed teeth or implant planning post-eruption failure. Mini-implant-assisted molar intrusion for severe skeletal open bite.",
            "monitoring": "Immediate referral to oral surgeon for ankylosed tooth assessment.",
            "urgency": "High Priority — refer within 2 weeks.",
        },
    },
}


# ---------------------------------------------------------------------------
# Tool Implementation Functions
# ---------------------------------------------------------------------------

def identify_critical_components(scores: dict) -> dict:
    """Analyzes PAR sub-scores against established clinical thresholds."""
    critical = []
    moderate = []
    normal = []

    for field, value in scores.items():
        if field.startswith("_") or field not in CLINICAL_THRESHOLDS:
            continue
        label = COMPONENT_LABELS.get(field, field)
        thresholds = CLINICAL_THRESHOLDS[field]

        if value >= thresholds["severe"]:
            critical.append({"component": label, "field": field, "score": value, "severity": "severe"})
        elif value >= thresholds["moderate"]:
            moderate.append({"component": label, "field": field, "score": value, "severity": "moderate"})
        else:
            normal.append({"component": label, "field": field, "score": value, "severity": "normal"})

    final = scores.get("_final_score", 0)
    if final <= 5:
        overall = "Excellent — minimal malocclusion"
    elif final <= 15:
        overall = "Acceptable — some malocclusion present"
    elif final <= 30:
        overall = "Moderate malocclusion — treatment recommended"
    else:
        overall = "Severe malocclusion — treatment strongly indicated"

    return {
        "critical_components": critical,
        "moderate_components": moderate,
        "normal_components": normal,
        "total_flagged": len(critical) + len(moderate),
        "overall_classification": overall,
    }


def lookup_treatment_guidance(component: str, severity: str) -> dict:
    """Retrieves evidence-based clinical treatment guidance for a specific PAR component."""
    guidance = TREATMENT_GUIDANCE.get(component, {}).get(severity)
    if not guidance:
        return {
            "component": component,
            "severity": severity,
            "summary": f"{component} is within acceptable clinical limits.",
            "recommendation": "No immediate orthodontic intervention required. Continue routine monitoring.",
            "monitoring": "Annual clinical review.",
            "urgency": "Routine",
        }
    return {"component": component, "severity": severity, **guidance}


def draft_clinical_summary(findings: list, final_score: int, patient_name: str, visit_status: str) -> dict:
    """Synthesizes all collected tool findings into a final prioritized clinical summary."""
    has_severe = any(f.get("severity") == "severe" for f in findings)
    has_moderate = any(f.get("severity") == "moderate" for f in findings)

    if has_severe:
        priority_level = "High Priority"
        priority_icon = "URGENT"
    elif has_moderate:
        priority_level = "Moderate Priority"
        priority_icon = "ATTENTION"
    else:
        priority_level = "Routine Monitoring"
        priority_icon = "ROUTINE"

    action_items = []
    for f in findings:
        if f.get("severity") in ("severe", "moderate"):
            action_items.append(
                f"[{f.get('urgency', 'Routine')}] {f['component']}: {f['recommendation']}"
            )

    if not action_items:
        action_items = ["No immediate orthodontic intervention required. Schedule routine follow-up at 6-month intervals."]

    summary_text = (
        f"CLINICAL AI SUMMARY — {patient_name.upper()} | Visit Phase: {visit_status}\n\n"
        f"Total PAR Score: {final_score} points\n"
        f"Overall Priority: [{priority_icon}] {priority_level}\n\n"
        f"PRIORITIZED ACTION PLAN:\n" +
        "\n".join(f"• {a}" for a in action_items) +
        f"\n\nAGENT REASONING: Analyzed {len(findings)} PAR components. "
        f"Identified {len([f for f in findings if f.get('severity') == 'severe'])} severe and "
        f"{len([f for f in findings if f.get('severity') == 'moderate'])} moderate irregularities. "
        f"Treatment recommendations are based on established British Orthodontic Society (BOS) "
        f"and PAR Index clinical guidelines."
    )

    return {
        "priority_level": priority_level,
        "summary": summary_text,
        "action_items_count": len(action_items),
        "high_priority_findings": sum(1 for f in findings if f.get("severity") == "severe"),
    }


def dispatch_tool(tool_name: str, tool_input: dict, scores: dict, patient_name: str, visit_status: str, final_score: int):
    """Routes Claude's tool calls to the appropriate Python implementation."""
    if tool_name == "identify_critical_components":
        return identify_critical_components(scores)
    elif tool_name == "lookup_treatment_guidance":
        return lookup_treatment_guidance(
            tool_input.get("component", ""),
            tool_input.get("severity", "moderate"),
        )
    elif tool_name == "draft_clinical_summary":
        findings = tool_input.get("findings", [])
        return draft_clinical_summary(findings, final_score, patient_name, visit_status)
    else:
        return {"error": f"Unknown tool: {tool_name}"}


# ---------------------------------------------------------------------------
# Agent Tool Definitions (sent to Claude as capabilities)
# ---------------------------------------------------------------------------

AGENT_TOOLS = [
    types.Tool(
        function_declarations=[
            types.FunctionDeclaration(
                name="identify_critical_components",
                description="Analyzes a patient's PAR (Peer Assessment Rating) sub-scores against established clinical thresholds. Returns a structured report of which components are at 'severe', 'moderate', or 'normal' levels. Must be called first to understand which components require further investigation.",
                parameters={
                    "type": "OBJECT",
                    "properties": {
                        "scores": {
                            "type": "OBJECT",
                            "description": "Dict of PAR component names to their raw integer scores.",
                        }
                    },
                    "required": ["scores"],
                },
            ),
            types.FunctionDeclaration(
                name="lookup_treatment_guidance",
                description="Retrieves evidence-based clinical treatment guidance for a specific PAR component at a given severity level. Returns recommendation, monitoring protocol, and urgency. Call this for each component flagged as 'severe' or 'moderate' by identify_critical_components.",
                parameters={
                    "type": "OBJECT",
                    "properties": {
                        "component": {
                            "type": "STRING",
                            "description": "The PAR component label (e.g. 'Overjet', 'Centreline Deviation').",
                        },
                        "severity": {
                            "type": "STRING",
                            "description": "The severity level returned by identify_critical_components.",
                        },
                    },
                    "required": ["component", "severity"],
                },
            ),
            types.FunctionDeclaration(
                name="draft_clinical_summary",
                description="Synthesizes all collected treatment guidance findings into a final, prioritized clinical summary report. Must be called last, after all relevant components have been investigated via lookup_treatment_guidance. Returns the overall priority level and a structured action plan.",
                parameters={
                    "type": "OBJECT",
                    "properties": {
                        "findings": {
                            "type": "ARRAY",
                            "description": "Array of findings from lookup_treatment_guidance calls.",
                            "items": {"type": "OBJECT"},
                        }
                    },
                    "required": ["findings"],
                },
            )
        ]
    )
]

SYSTEM_PROMPT = """You are an expert orthodontic clinical AI agent assisting with PAR (Peer Assessment Rating) Index analysis.

Your role is to systematically analyze a patient's PAR score data through a structured tool-use workflow:

1. FIRST, always call identify_critical_components to assess which PAR sub-scores exceed clinical thresholds.
2. THEN, for each component flagged as 'severe' or 'moderate', call lookup_treatment_guidance to retrieve specific clinical guidance. Call this tool once per flagged component.
3. FINALLY, call draft_clinical_summary with ALL the findings you collected from lookup_treatment_guidance to produce the final report.

Be systematic and thorough. If there are multiple flagged components, investigate each one before drafting the summary. Your reasoning should be clinically grounded and evidence-based. Always complete the full tool loop before giving a final answer."""


# ---------------------------------------------------------------------------
# Main Agent Endpoint
# ---------------------------------------------------------------------------

@router.post("/analyze", response_model=AgentAnalyzeResponse)
async def analyze_par_with_agent(
    payload: AgentAnalyzeRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_approved_user),
):
    """
    AI Agent endpoint: runs a multi-step Claude tool-use loop to analyze
    PAR scores and produce a prioritized clinical treatment recommendation.

    The agent autonomously decides which tools to invoke and in what order,
    constituting genuine agentic reasoning — not a single-prompt wrapper.
    """
    api_key = config.settings.GEMINI_API_KEY
    if not api_key or api_key == "your_gemini_api_key_here":
        raise HTTPException(
            status_code=503,
            detail="GEMINI_API_KEY not configured. Please add it to your .env file.",
        )

    # Guard against free-tier quota exhaustion before making any API call
    _check_rate_limit(str(current_user.id))

    client = genai.Client(api_key=api_key)

    scores = {
        "upper_anterior_score":                    payload.upper_anterior_score,
        "lower_anterior_score":                    payload.lower_anterior_score,
        "overjet_score":                           payload.overjet_score,
        "overbite_score":                          payload.overbite_score,
        "centreline_score":                        payload.centreline_score,
        "buccal_occlusion_antero_posterior_score": payload.buccal_occlusion_antero_posterior_score,
        "buccal_occlusion_transverse_score":       payload.buccal_occlusion_transverse_score,
        "buccal_occlusion_vertical_score":         payload.buccal_occlusion_vertical_score,
        "_final_score":                            payload.final_score,
    }

    user_message = (
        f"Please analyze the following PAR Index assessment for patient '{payload.patient_name}' "
        f"(Visit Phase: {payload.visit_status}, ML Model: {payload.model_version}).\n\n"
        f"PAR Score Data:\n"
        f"- Final Weighted Score: {payload.final_score}\n"
        f"- Upper Anterior: {payload.upper_anterior_score}\n"
        f"- Lower Anterior: {payload.lower_anterior_score}\n"
        f"- Overjet: {payload.overjet_score}\n"
        f"- Overbite: {payload.overbite_score}\n"
        f"- Centreline: {payload.centreline_score}\n"
        f"- Buccal A-P: {payload.buccal_occlusion_antero_posterior_score}\n"
        f"- Buccal Transverse: {payload.buccal_occlusion_transverse_score}\n"
        f"- Buccal Vertical: {payload.buccal_occlusion_vertical_score}\n\n"
        f"Use your tools to systematically identify critical components, retrieve treatment guidance "
        f"for each flagged area, and produce a final clinical summary."
    )

    reasoning_steps = []
    final_summary = ""
    critical_components = []
    priority_level = "Routine Monitoring"
    agent_model_used = "gemini-3.5-flash"
    max_iterations = 6   # 4 turns is typical (identify + N lookups + summary); 6 is a safe ceiling

    chat = client.chats.create(
        model=agent_model_used,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            tools=AGENT_TOOLS,
            temperature=0.0,
        )
    )

    try:
        response = chat.send_message(user_message)

        for _ in range(max_iterations):
            if response.function_calls:
                tool_results = []

                for function_call in response.function_calls:
                    tool_name = function_call.name
                    # function_call.args is a dict of the input schema
                    tool_input = function_call.args if isinstance(function_call.args, dict) else dict(function_call.args)

                    result = dispatch_tool(
                        tool_name, tool_input, scores,
                        payload.patient_name, payload.visit_status, payload.final_score
                    )

                    reasoning_steps.append({
                        "step": len(reasoning_steps) + 1,
                        "tool": tool_name,
                        "input": tool_input,
                        "result": result,
                    })

                    if tool_name == "identify_critical_components":
                        critical_components = (
                            [c["component"] for c in result.get("critical_components", [])] +
                            [c["component"] for c in result.get("moderate_components", [])]
                        )

                    if tool_name == "draft_clinical_summary":
                        priority_level = result.get("priority_level", "Routine Monitoring")
                        final_summary = result.get("summary", "")

                    tool_results.append(
                        types.Part.from_function_response(
                            name=tool_name,
                            response={"result": result}
                        )
                    )

                # Send the tool responses back to Gemini
                response = chat.send_message(tool_results)
            else:
                if response.text and not final_summary:
                    final_summary = response.text
                break
    except errors.APIError as e:
        # Catch any 503 (High Demand) or 429 (Quota exceeded) and let frontend handle it via Retry-After
        if e.code == 503 or e.code == 429 or "503" in str(e):
            raise HTTPException(status_code=429, detail="The AI model is experiencing high demand. Please wait a moment before retrying.", headers={"Retry-After": "15"})
        raise
    except Exception as e:
        if "503" in str(e) or "UNAVAILABLE" in str(e):
            raise HTTPException(status_code=429, detail="The AI model is experiencing high demand. Please wait a moment before retrying.", headers={"Retry-After": "15"})
        raise

    if not final_summary:
        final_summary = (
            "Agent analysis completed. Review the reasoning steps above "
            "for detailed clinical findings and recommendations."
        )

    return AgentAnalyzeResponse(
        reasoning_steps=reasoning_steps,
        final_summary=final_summary,
        critical_components=critical_components,
        priority_level=priority_level,
        agent_model=agent_model_used,
    )

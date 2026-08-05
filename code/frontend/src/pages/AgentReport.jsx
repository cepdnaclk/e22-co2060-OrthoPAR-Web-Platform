import React, { useState, useEffect, useRef } from "react";
import { runAgentAnalysis } from "../utils/api";
import "./AgentReport.css";

/**
 * AgentReport — UI panel for the OrthoPAR Clinical AI Agent
 *
 * Shows:
 *  1. "Generate AI Report" button
 *  2. Loading state with animated steps
 *  3. Agent reasoning trace (step-by-step tool calls)
 *  4. Final prioritized clinical summary
 */
const TOOL_LABELS = {
  identify_critical_components: "🔍 Identify Critical Components",
  lookup_treatment_guidance: "📚 Lookup Treatment Guidance",
  draft_clinical_summary: "📝 Draft Clinical Summary",
};

const PRIORITY_CONFIG = {
  "High Priority": {
    icon: "🔴",
    cls: "priority-high",
    label: "High Priority",
    desc: "Immediate specialist referral recommended",
  },
  "Moderate Priority": {
    icon: "🟡",
    cls: "priority-moderate",
    label: "Moderate Priority",
    desc: "Schedule treatment within 6 weeks",
  },
  "Routine Monitoring": {
    icon: "🟢",
    cls: "priority-routine",
    label: "Routine Monitoring",
    desc: "No urgent intervention required",
  },
};

function ToolCallCard({ step }) {
  const [expanded, setExpanded] = useState(false);
  const label = TOOL_LABELS[step.tool] || step.tool;

  return (
    <div className="agent-tool-card">
      <button
        className="agent-tool-header"
        onClick={() => setExpanded((e) => !e)}
      >
        <span className="agent-step-badge">Step {step.step}</span>
        <span className="agent-tool-name">{label}</span>
        <span className="agent-expand-icon">{expanded ? "▲" : "▼"}</span>
      </button>

      {expanded && (
        <div className="agent-tool-body">
          {step.tool === "identify_critical_components" && (
            <IdentifyResult result={step.result} />
          )}
          {step.tool === "lookup_treatment_guidance" && (
            <GuidanceResult result={step.result} />
          )}
          {step.tool === "draft_clinical_summary" && (
            <SummaryResult result={step.result} />
          )}
        </div>
      )}
    </div>
  );
}

function IdentifyResult({ result }) {
  return (
    <div className="agent-result">
      <div className="agent-result-label">Overall Classification</div>
      <div className="agent-classification">{result.overall_classification}</div>
      <div style={{ marginTop: 12 }}>
        {result.critical_components?.length > 0 && (
          <div>
            <div className="agent-severity-header severity-critical">
              🔴 Severe ({result.critical_components.length})
            </div>
            {result.critical_components.map((c, i) => (
              <div key={i} className="agent-component-row severity-critical-bg">
                <strong>{c.component}</strong>
                <span className="agent-score-chip">score: {c.score}</span>
              </div>
            ))}
          </div>
        )}
        {result.moderate_components?.length > 0 && (
          <div style={{ marginTop: 8 }}>
            <div className="agent-severity-header severity-moderate">
              🟡 Moderate ({result.moderate_components.length})
            </div>
            {result.moderate_components.map((c, i) => (
              <div key={i} className="agent-component-row severity-moderate-bg">
                <strong>{c.component}</strong>
                <span className="agent-score-chip">score: {c.score}</span>
              </div>
            ))}
          </div>
        )}
        {result.normal_components?.length > 0 && (
          <div style={{ marginTop: 8 }}>
            <div className="agent-severity-header severity-normal">
              🟢 Normal ({result.normal_components.length})
            </div>
            {result.normal_components.map((c, i) => (
              <div key={i} className="agent-component-row severity-normal-bg">
                <strong>{c.component}</strong>
                <span className="agent-score-chip">score: {c.score}</span>
              </div>
            ))}
          </div>
        )}
      </div>
      <div className="agent-flagged-count">
        Total flagged: {result.total_flagged} component(s)
      </div>
    </div>
  );
}

function GuidanceResult({ result }) {
  return (
    <div className="agent-result">
      <div className="agent-guidance-header">
        <span className="agent-component-tag">{result.component}</span>
        <span
          className={`agent-severity-pill ${
            result.severity === "severe" ? "pill-severe" : "pill-moderate"
          }`}
        >
          {result.severity}
        </span>
      </div>
      <div className="agent-guidance-row">
        <div className="agent-guidance-label">Summary</div>
        <div className="agent-guidance-text">{result.summary}</div>
      </div>
      <div className="agent-guidance-row">
        <div className="agent-guidance-label">Recommendation</div>
        <div className="agent-guidance-text">{result.recommendation}</div>
      </div>
      <div className="agent-guidance-row">
        <div className="agent-guidance-label">Monitoring</div>
        <div className="agent-guidance-text">{result.monitoring}</div>
      </div>
      <div className="agent-urgency-tag">{result.urgency}</div>
    </div>
  );
}

function SummaryResult({ result }) {
  return (
    <div className="agent-result">
      <div style={{ display: "flex", gap: 12, marginBottom: 8 }}>
        <div className="agent-mini-stat">
          <div className="agent-mini-val">{result.action_items_count}</div>
          <div className="agent-mini-label">Action Items</div>
        </div>
        <div className="agent-mini-stat">
          <div className="agent-mini-val">{result.high_priority_findings}</div>
          <div className="agent-mini-label">High Priority</div>
        </div>
      </div>
      <div className="agent-guidance-label" style={{ marginBottom: 4 }}>Priority Level</div>
      <div className="agent-priority-chip">{result.priority_level}</div>
    </div>
  );
}

function LoadingState() {
  const steps = [
    "Connecting to Google Gemini...",
    "Analyzing PAR score components...",
    "Retrieving clinical treatment guidance...",
    "Synthesizing clinical summary...",
  ];
  const [activeStep, setActiveStep] = React.useState(0);

  React.useEffect(() => {
    const t = setInterval(() => {
      setActiveStep((s) => (s + 1) % steps.length);
    }, 1800);
    return () => clearInterval(t);
  }, []);

  return (
    <div className="agent-loading">
      <div className="agent-spinner" />
      <div className="agent-loading-title">AI Agent Running</div>
      <div className="agent-loading-steps">
        {steps.map((s, i) => (
          <div
            key={i}
            className={`agent-loading-step ${i === activeStep ? "active" : ""} ${
              i < activeStep ? "done" : ""
            }`}
          >
            <span className="agent-step-dot">
              {i < activeStep ? "✓" : i === activeStep ? "●" : "○"}
            </span>
            {s}
          </div>
        ))}
      </div>
    </div>
  );
}

export default function AgentReport({ scoreData, patientName, visitStatus }) {
  const [state, setState] = useState("idle"); // idle | loading | done | error | ratelimit
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const [retryIn, setRetryIn] = useState(0); // seconds remaining for rate-limit cooldown
  const [totalCooldown, setTotalCooldown] = useState(60); // total initial cooldown seconds
  const countdownRef = useRef(null);

  function startCountdown(seconds) {
    setTotalCooldown(seconds);
    setRetryIn(seconds);
    clearInterval(countdownRef.current);
    countdownRef.current = setInterval(() => {
      setRetryIn((s) => {
        if (s <= 1) {
          clearInterval(countdownRef.current);
          setState("idle");  // auto-reset to idle when cooldown expires
          return 0;
        }
        return s - 1;
      });
    }, 1000);
  }

  useEffect(() => () => clearInterval(countdownRef.current), []);

  async function handleRun() {
    setState("loading");
    setError(null);
    setResult(null);
    try {
      const data = await runAgentAnalysis({
        ...scoreData,
        patient_name: patientName || "Patient",
        visit_status: visitStatus || "Unknown",
        model_version: scoreData?.model_version || "v1.0.0",
      });
      setResult(data);
      setState("done");
    } catch (err) {
      if (err.status === 429) {
        setState("ratelimit");
        startCountdown(err.retryAfter || 60);
      } else {
        setError(err.message || "Agent analysis failed.");
        setState("error");
      }
    }
  }

  const priorityCfg =
    result ? PRIORITY_CONFIG[result.priority_level] || PRIORITY_CONFIG["Routine Monitoring"] : null;

  return (
    <div className="agent-report-panel">
      {/* Header */}
      <div className="agent-panel-header">
        <div className="agent-panel-title">
          <span className="agent-icon" style={{ display: "flex", alignItems: "center", color: "#8b5cf6" }}>
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
              <path d="m12 3-1.912 5.813a2 2 0 0 1-1.275 1.275L3 12l5.813 1.912a2 2 0 0 1 1.275 1.275L12 21l1.912-5.813a2 2 0 0 1 1.275-1.275L21 12l-5.813-1.912a2 2 0 0 1-1.275-1.275L12 3Z" />
            </svg>
          </span>
          AI Clinical Agent Analysis
        </div>
        <div className="agent-panel-subtitle">
          Powered by Google Gemini — multi-step tool-use reasoning
        </div>
      </div>

      {/* Idle: Show launch button */}
      {state === "idle" && (
        <div className="agent-idle">
          <div className="agent-idle-description">
            The AI agent will autonomously analyze each PAR component using three
            specialized clinical tools, then synthesize a prioritized treatment plan.
          </div>
          <div className="agent-tool-pills">
            <span className="agent-pill">🔍 Identify Critical Components</span>
            <span className="agent-pill">📚 Lookup Treatment Guidance</span>
            <span className="agent-pill">📝 Draft Clinical Summary</span>
          </div>
          <button className="agent-run-btn" onClick={handleRun}>
            Generate AI Report
          </button>
        </div>
      )}

      {/* Loading */}
      {state === "loading" && <LoadingState />}

      {/* Error */}
      {state === "error" && (
        <div className="agent-error">
          <div className="agent-error-icon">⚠️</div>
          <div className="agent-error-msg">{error}</div>
          <button className="agent-retry-btn" onClick={handleRun}>
            Retry
          </button>
        </div>
      )}

      {/* Rate limit cooldown */}
      {state === "ratelimit" && (
        <div className="agent-error">
          <div className="agent-error-icon">⏱️</div>
          <div className="agent-error-msg">
            Rate limit reached — the AI agent can only be called a few times per minute
            to protect the free-tier API quota.
          </div>
          <div className="agent-cooldown-ring">
            <svg viewBox="0 0 44 44" className="agent-cooldown-svg">
              <circle cx="22" cy="22" r="18" className="agent-cooldown-track" />
              <circle cx="22" cy="22" r="18" className="agent-cooldown-fill" style={{ animationDuration: `${totalCooldown}s` }} />
            </svg>
            <div className="agent-cooldown-number">{retryIn}s</div>
          </div>
          <div className="agent-cooldown-label">Ready to retry when cooldown expires…</div>
        </div>
      )}

      {/* Done: Show results */}
      {state === "done" && result && (
        <div className="agent-results">
          {/* Priority Banner */}
          <div className={`agent-priority-banner ${priorityCfg.cls}`}>
            <div className="agent-priority-icon">{priorityCfg.icon}</div>
            <div>
              <div className="agent-priority-label">{priorityCfg.label}</div>
              <div className="agent-priority-desc">{priorityCfg.desc}</div>
            </div>
            <div className="agent-model-tag">via {result.agent_model}</div>
          </div>

          {/* Critical Components Summary */}
          {result.critical_components?.length > 0 && (
            <div className="agent-flagged-summary">
              <div className="agent-flagged-title">Flagged Components</div>
              <div className="agent-flagged-chips">
                {result.critical_components.map((c, i) => (
                  <span key={i} className="agent-flagged-chip">{c}</span>
                ))}
              </div>
            </div>
          )}

          {/* Reasoning Trace */}
          <div className="agent-section-title">Agent Reasoning Trace</div>
          <div className="agent-tool-list">
            {result.reasoning_steps.map((step, i) => (
              <ToolCallCard key={i} step={step} />
            ))}
          </div>

          {/* Final Clinical Summary */}
          <div className="agent-section-title" style={{ marginTop: 20 }}>
            Final Clinical Summary
          </div>
          <div className="agent-final-summary">
            <pre className="agent-summary-pre">{result.final_summary}</pre>
          </div>

          {/* Re-run */}
          <button className="agent-rerun-btn" onClick={handleRun}>
            Re-run Agent Analysis
          </button>
        </div>
      )}
    </div>
  );
}

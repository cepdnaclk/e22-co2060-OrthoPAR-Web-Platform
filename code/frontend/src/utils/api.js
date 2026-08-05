const BASE_URL = import.meta.env.VITE_API_URL || "";

function getToken() {
  return localStorage.getItem("orthopar_token");
}

async function request(path, options = {}) {
  const token = getToken();
  const headers = {
    ...(options.headers || {}),
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  };

  const res = await fetch(`${BASE_URL}${path}`, { ...options, headers });
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      detail = body.detail || detail;
    } catch {}
    // Attach Retry-After seconds for 429 responses so callers can surface it
    if (res.status === 429) {
      const retryAfter = res.headers.get("Retry-After");
      const parsed = retryAfter ? Number.parseInt(retryAfter, 10) : NaN;
      const err = new Error(detail);
      err.retryAfter = Number.isFinite(parsed) ? parsed : 60;
      err.status = 429;
      throw err;
    }
    throw new Error(detail);
  }
  return res.json();
}

// ── Auth ──────────────────────────────────────────────────────────────────────

export async function login(email, password) {
  const form = new URLSearchParams();
  form.append("username", email);
  form.append("password", password);

  const res = await fetch(`${BASE_URL}/login`, {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: form.toString(),
  });

  if (!res.ok) {
    let detail = "Login failed";
    try { detail = (await res.json()).detail || detail; } catch {}
    throw new Error(detail);
  }

  const data = await res.json();
  localStorage.setItem("orthopar_token", data.access_token);
  return data;
}

export async function googleAuth(idToken) {
  const res = await fetch(`${BASE_URL}/auth/google`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ id_token: idToken }),
  });

  if (!res.ok) {
    let detail = "Google authentication failed";
    try { detail = (await res.json()).detail || detail; } catch {}
    throw new Error(detail);
  }

  const data = await res.json();
  localStorage.setItem("orthopar_token", data.access_token);
  return data;
}

export async function register(email, fullName, password, hospitalName, slmcRegistrationNumber, specialty, phoneNumber) {
  return request("/register", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ 
      email, 
      full_name: fullName, 
      password,
      hospital_name: hospitalName || null,
      slmc_registration_number: slmcRegistrationNumber || null,
      specialty: specialty || null,
      phone_number: phoneNumber || null
    }),
  });
}

export function logout() {
  localStorage.removeItem("orthopar_token");
}

export async function getMe() {
  return request("/users/me");
}

export async function updateProfile(data) {
  return request("/users/me", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
}

export async function updatePassword(current_password, new_password) {
  return request("/users/me/password", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ current_password, new_password }),
  });
}

// ── Patients ──────────────────────────────────────────────────────────────────

export async function getPatients() {
  return request("/api/analysis/patients");
}

export async function createPatient(name, treatmentStatus, hospitalPatientId, dateOfBirth, gender) {
  return request("/api/analysis/patients", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ 
      name, 
      treatment_status: treatmentStatus,
      hospital_patient_id: hospitalPatientId || null,
      date_of_birth: dateOfBirth || null,
      gender: gender || null
    }),
  });
}

export async function getPatient(patientId) {
  return request(`/api/analysis/patients/${patientId}`);
}

// ── Visits ────────────────────────────────────────────────────────────────────

export async function createVisit(patientId, notes = "", status = "Pre-Treatment") {
  return request("/api/analysis/visits", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ patient_id: patientId, notes, status }),
  });
}

// ── Scans ─────────────────────────────────────────────────────────────────────

export async function uploadScan(visitId, fileType, file) {
  const token = getToken();
  const authHeaders = token ? { Authorization: `Bearer ${token}` } : {};

  // 1. Ask backend for an upload URL
  const urlRes = await fetch(`${BASE_URL}/api/analysis/scans/upload-url?visit_id=${visitId}&filename=${encodeURIComponent(file.name)}`, {
    headers: authHeaders
  });

  if (!urlRes.ok) {
    let detail = `Failed to get upload URL (${urlRes.status})`;
    try { detail = (await urlRes.json()).detail || detail; } catch {}
    throw new Error(detail);
  }

  const { upload_url, method, direct_upload, object_key } = await urlRes.json();

  if (direct_upload) {
    // 2. Direct S3 Upload
    const s3Res = await fetch(upload_url, {
      method: method,
      headers: {
        "Content-Type": "application/octet-stream"
      },
      body: file
    });

    if (!s3Res.ok) {
      throw new Error(`Direct upload failed (${s3Res.status})`);
    }

    // 3. Confirm with backend
    const confirmRes = await fetch(`${BASE_URL}/api/analysis/scans/confirm`, {
      method: "POST",
      headers: {
        ...authHeaders,
        "Content-Type": "application/json"
      },
      body: JSON.stringify({
        visit_id: visitId,
        file_type: fileType,
        object_key: object_key
      })
    });

    if (!confirmRes.ok) {
      let detail = `Upload confirmation failed (${confirmRes.status})`;
      try { detail = (await confirmRes.json()).detail || detail; } catch {}
      throw new Error(detail);
    }
    return confirmRes.json();
  }

  // Fallback: Local upload (send file through backend)
  const formData = new FormData();
  formData.append("file", file);

  const res = await fetch(`${BASE_URL}/api/analysis/scans?visit_id=${visitId}&file_type=${encodeURIComponent(fileType)}`, {
    method: "POST",
    headers: authHeaders,
    body: formData,
  });

  if (!res.ok) {
    let detail = `Upload failed (${res.status})`;
    try { detail = (await res.json()).detail || detail; } catch {}
    throw new Error(detail);
  }
  return res.json();
}

// ── ML Pipeline ───────────────────────────────────────────────────────────────

export async function extractLandmarks(scanId) {
  return request(`/api/analysis/landmarks/extract/${scanId}`, { method: "POST" });
}

export async function calculateScore(visitId) {
  return request(`/api/analysis/landmarks/calculate/${visitId}`, { method: "POST" });
}

export async function saveManualScore(visitId, scoreData) {
  return request(`/api/analysis/scores/manual/${visitId}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(scoreData),
  });
}

export async function getReports() {
  return request("/api/analysis/reports");
}

export async function getPatientReport(patientId) {
  return request(`/api/analysis/patients/${patientId}/report`);
}

export async function getAuditLogs(params = {}) {
  const query = new URLSearchParams();
  if (params.action) query.append("action", params.action);
  if (params.from_date) query.append("from_date", params.from_date);
  if (params.to_date) query.append("to_date", params.to_date);
  if (params.skip !== undefined) query.append("skip", params.skip);
  if (params.limit !== undefined) query.append("limit", params.limit);
  
  return request(`/api/analysis/audit-logs?${query.toString()}`);
}

// ── Admin Endpoints ─────────────────────────────────────────────────────────

export async function getAdminStats() {
  return request("/api/admin/stats");
}

export async function getAdminUsers() {
  return request("/api/admin/users");
}

export async function getPendingUsers() {
  return request("/api/admin/users/pending");
}

export async function approveUser(userId, reason = "") {
  return request(`/api/admin/users/${userId}/approve`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ reason }),
  });
}

export async function rejectUser(userId, reason = "") {
  return request(`/api/admin/users/${userId}/reject`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ reason }),
  });
}

export async function disableUser(userId, reason = "") {
  return request(`/api/admin/users/${userId}/disable`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ reason }),
  });
}

export async function changeUserRole(userId, newRole, reason = "") {
  return request(`/api/admin/users/${userId}/role`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ new_role: newRole, reason }),
  });
}

export async function getAdminAuditLogs(params = {}) {
  const query = new URLSearchParams();
  if (params.user_email) query.append("user_email", params.user_email);
  if (params.action) query.append("action", params.action);
  if (params.log_status) query.append("log_status", params.log_status);
  if (params.from_date) query.append("from_date", params.from_date);
  if (params.to_date) query.append("to_date", params.to_date);
  if (params.skip !== undefined) query.append("skip", params.skip);
  if (params.limit !== undefined) query.append("limit", params.limit);

  return request(`/api/admin/audit-logs?${query.toString()}`);
}

export async function getSecurityEvents() {
  return request("/api/admin/security-events");
}

export async function getRecentSecurityAlerts() {
  return request("/api/admin/security-events/recent");
}


// ── Model Management ──────────────────────────────────────────────────────────

export async function getActiveMLModel() {
  return request("/api/ml-models/active");
}

export async function getMLModels() {
  return request("/api/ml-models");
}

export async function uploadMLModel(name, version, file) {
  const token = getToken();
  const formData = new FormData();
  formData.append("name", name);
  formData.append("version", version);
  formData.append("file", file);

  const res = await fetch(`${BASE_URL}/api/ml-models/upload`, {
    method: "POST",
    headers: token ? { Authorization: `Bearer ${token}` } : {},
    body: formData,
  });

  if (!res.ok) {
    let detail = "Model upload failed";
    try { detail = (await res.json()).detail || detail; } catch {}
    throw new Error(detail);
  }
  return res.json();
}

export async function activateMLModel(modelId) {
  return request(`/api/ml-models/${modelId}/activate`, { method: "PUT" });
}

// ── AI Agent ───────────────────────────────────────────────────────────────────

/**
 * Calls the Claude-powered clinical AI agent to analyze a PAR score.
 * The agent runs a multi-step tool-use loop (identify → lookup → summarize).
 *
 * @param {Object} scoreData - PAR score fields + patient_name, visit_status, model_version
 * @returns {Object} { reasoning_steps, final_summary, critical_components, priority_level, agent_model }
 */
export async function runAgentAnalysis(scoreData) {
  return request("/api/agent/analyze", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(scoreData),
  });
}

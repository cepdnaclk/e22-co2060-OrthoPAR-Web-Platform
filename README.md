# Clinical Automated PAR Index System

[📺 Watch the Video Demonstration here]([https://youtu.be/placeholder-demo-link](https://drive.google.com/file/d/14BnqnRKs7cyZICCvw4xe05cZ-A8VZlLE/view?usp=sharing))

The **Clinical Automated PAR Index System** is a robust, web based software platform designed to automate the calculation of the Peer Assessment Rating (PAR) Index for orthodontic treatment. It replaces the conventional manual scoring process, which is time consuming, labor intensive, and subject to examiner variability with an objective, machine-learning powered solution suitable for real world clinical environments.

The platform supports the complete clinical workflow, including:

- **3D Scan Upload** — Clinicians upload STL dental scan files (upper arch, lower arch, buccal)
- **ML Landmark Extraction** — TensorFlow models automatically identify anatomical landmarks from 3D meshes
- **PAR Score Calculation** — Weighted clinical PAR scores are computed from the predicted landmarks
- **Patient Management** — Full CRUD operations for patients, scans, and historical PAR assessments
- **Secure Authentication** — JWT-based auth with role-based access for clinicians

## Key features

- **Automated ML Pipeline:** Upload an STL scan → ML extracts landmarks → PAR score is calculated automatically
- **ML Model Management:** Admins can dynamically hot-swap and version TensorFlow models via the UI with zero downtime
- **Secure Authentication:** JWT-based auth with Role-Based Access Control (RBAC) and Google OAuth integration
- **Unified Storage System:** Securely stores patient scans locally or in AWS S3 buckets
- **Audit Trail:** Comprehensive medical-grade logging of all record changes and analysis executions
- **Secure 3D Visualization:** Clinician friendly user interface for interacting with 3D dental models
- **Clinical Data Security:** Secure patient data storage with JWT authentication and password hashing
- **Scalable Architecture:** Built to support multi institution use and high volume clinical data
- **Rigorous Testing:** 16 automated tests including full ML integration tests with real clinical data

Built to transition existing research prototypes into a production ready system, this platform aims to significantly improve diagnostic consistency and objectivity while enabling large scale outcome analysis for the international orthodontic community.

---

## 🛠️ Tech Stack

- **Frontend:** React (Vite), Node.js (v18+)
- **Backend:** Python 3.12, FastAPI, Uvicorn
- **Database:** PostgreSQL (Production) / SQLite (Local Development)
- **Machine Learning:** TensorFlow (for 3D mesh spatial recognition), Trimesh
- **AI Agent:** Google Gemini API (gemini-3.5-flash)
- **Storage:** AWS S3 (with local file fallback)
- **Infrastructure:** Docker, Docker Compose

---

## 🚀 Docker Deployment (Recommended)

The platform is fully containerized across three isolated networks to eliminate OS and Python version discrepancies. This is the **strongly recommended** approach for both local visualization and production mapping.

### Quick Start with Docker

Ensure you have [Docker Desktop](https://www.docker.com/) running locally.

```bash
# 1. Clone the repository natively
git clone https://github.com/cepdnaclk/e22-co2060-OrthoPAR-Web-Platform.git
cd e22-co2060-OrthoPAR-Web-Platform

# 2. Configure Environment Variables
# Create a .env file in the root directory for Docker
echo "GOOGLE_CLIENT_ID=your-google-client-id.apps.googleusercontent.com" > .env
echo "VITE_GOOGLE_CLIENT_ID=your-google-client-id.apps.googleusercontent.com" >> .env
echo "GEMINI_API_KEY=AIzaSy..." >> .env

# 3. Build and launch the full ecosystem in the background
docker compose up -d --build
```

> The React Dashboard is now securely available at `http://localhost:5173`.
> The backend runs internally via Uvicorn, and PostgreSQL initializes natively inside an attached Docker volume!

---

## 💻 Manual Setup & Installation (Local Development)

### Prerequisites

| Requirement        | Purpose                                                                             |
| ------------------ | ----------------------------------------------------------------------------------- |
| **Python 3.12**    | Backend runtime (**Strictly 3.12**; TensorFlow ML dependencies will crash on 3.14+) |
| **Node 18+ (npm)** | Frontend React Native UI architecture compilation                                   |
| **Git LFS**        | Downloads the ML model files (~120MB) and test STL scans                            |
| **PostgreSQL**     | Docker handles this dynamically, but required if running bare-metal                 |

> [!IMPORTANT]
> **Git LFS is required.** The ML model files (`.h5`, ~40MB each) and test STL fixtures are stored using Git Large File Storage. Without Git LFS installed, you will get 136-byte pointer files instead of real models, and the ML pipeline will not work.

### Installation Steps

**Step 1: Install Git LFS** (one-time setup, skip if already installed)

```bash
# Install Git LFS (choose one method):
# Windows (with Git for Windows): Git LFS is often included. If not:
git lfs install

# macOS:
brew install git-lfs && git lfs install

# Ubuntu/Debian:
sudo apt install git-lfs && git lfs install
```

**Step 2: Clone the repository**

```bash
git clone https://github.com/cepdnaclk/e22-co2060-OrthoPAR-Web-Platform.git
cd e22-co2060-OrthoPAR-Web-Platform
```

> If Git LFS is installed, the `.h5` model files and `.stl` test fixtures will be downloaded automatically during clone.

**Step 3: Verify ML model files are real** (not LFS pointers)

```bash
# Each file should be ~40MB, NOT 136 bytes
ls -la code/backend/ml_models/

# If files are 136 bytes (LFS pointers), run:
git lfs pull
```

**Step 4: Set up Python Virtual Environment (Python 3.12 Required)**

```bash
python -m venv venv_ml

# Activate:
.\venv_ml\Scripts\activate    # Windows
source venv_ml/bin/activate   # Linux/Mac
```

**Step 5: Install Dependencies**

```bash
pip install -r code/backend/requirements.txt
```

> This installs TensorFlow, Trimesh, FastAPI, SQLAlchemy, and Authentication packages.

**Step 6: Configure Environment**

```bash
# Copy the example environment files
cp code/backend/.env.example code/backend/.env
cp code/frontend/.env.example code/frontend/.env

# Update code/backend/.env and code/frontend/.env with your GOOGLE_CLIENT_ID.
# Also ensure GEMINI_API_KEY is set in code/backend/.env for the AI Agent.

# (Optional) Override SQLite DB for testing
echo "DATABASE_URL=sqlite:///./orthopar.db" > code/backend/.env
```

**Step 7: Run the Backend Server**

```bash
uvicorn main:app --reload --app-dir code/backend
```

**Step 8: Run the React Frontend (Separate Terminal)**

```bash
cd code/frontend
npm install
npm run dev
```

> The full UI Dashboard will load at `http://localhost:5173`.

---

## Running Tests

### Full Test Suite (16 tests)

```bash
pytest code/backend/tests/ -v -s
```

This runs:

- **6 unit tests** (`test_math.py`) — PAR score calculation with synthetic data
- **10 integration tests** (`test_ml_integration.py`) — Real STL → TensorFlow ML → PAR Score pipeline

> [!NOTE]
> The ML integration tests require real `.h5` model files and STL test fixtures. If these are missing (e.g., LFS not configured), the ML tests will auto-skip gracefully.

### Live E2E Test (requires running server)

```bash
# In one terminal: start the server
uvicorn main:app --app-dir code/backend

# In another terminal: run the E2E test
python code/backend/tests/live_e2e_ml_test.py
```

This runs the complete user workflow: Register → Login → Create Patient → Upload STLs → ML Extraction → PAR Score Calculation.

---

## API Endpoints

| Method | Endpoint                                         | Auth | Description                     |
| ------ | ------------------------------------------------ | ---- | ------------------------------- |
| POST   | `/register`                                      | No   | Register a new clinician        |
| POST   | `/login`                                         | No   | Login and receive JWT token     |
| GET    | `/users/me`                                      | Yes  | Get current user info           |
| POST   | `/api/analysis/patients`                         | Yes  | Create a patient                |
| GET    | `/api/analysis/patients`                         | Yes  | List all patients               |
| GET    | `/api/analysis/patients/{id}`                    | Yes  | Get patient with scans & scores |
| POST   | `/api/analysis/scans`                            | Yes  | Upload an STL scan              |
| POST   | `/api/analysis/landmarks/extract/{scan_id}`      | Yes  | Run ML landmark extraction      |
| POST   | `/api/analysis/landmarks/calculate/{patient_id}` | Yes  | Calculate PAR score             |

## Architecture & Documentation

- [Model Management & Safety Architecture](./docs/model_management_architecture.md): Detailed documentation covering the ML pipeline's Zero-Downtime Hot-Swapping, Role-Based Access Control, Zip Path Traversal protection, and Clinical Safety Data Integrity.

---

## Project Structure

```
.
├── docker-compose.yml       # Global Multi-Container Orchestration definition
├── code/backend/
│   ├── Dockerfile           # Python 3.12-slim FastAPI specifications
│   ├── main.py              # FastAPI app entry point + ML model auto-seeding
│   ├── models.py            # SQLAlchemy models (User, Patient, Scan, Landmark, ParScore)
│   ├── schemas.py           # Pydantic request/response schemas
│   ├── auth.py              # JWT authentication & password hashing
│   ├── database.py          # PostgreSQL/SQLite hybrid connection
│   ├── app/
│   │   ├── ml_inference.py  # TensorFlow ML landmark prediction layer
│   │   ├── calculator.py    # Clinical PAR score calculation logic
│   │   └── routes/          # RESTful feature API bindings
│   ├── ml_models/           # TensorFlow .h5 model weights (Git LFS)
│   └── tests/               # Pytest suite testing Math invariants & API mocking
└── code/frontend/
    ├── Dockerfile           # Node compilation -> NGINX Alpine routing deployment
    ├── package.json         # React Vite Dependency Ledger
    └── src/
        ├── App.jsx          # React Router centralized navigation hierarchy
        ├── components/
        │   └── ThreeViewer.jsx  # Complex Auto-Scaling Three.js STL & Pointcloud grid
        ├── pages/           # Dedicated analytical workflows (Dashboard, Studio, Auth)
        └── utils/api.js     # Axios/Fetch bindings synchronizing UI to backend
```

---

## 🤖 AI Agent Architecture

OrthoPAR includes a real AI Agent (not just a chatbot) built using the **Google Gemini API with tool use**, integrated into the clinical reporting workflow.

### How It Works

The agent is exposed at `POST /api/agent/analyze` and runs a **genuine multi-step reasoning loop**:

```
PAR Score Data
     ↓
[Gemini receives scores + 3 available tools]
     ↓
Step 1: identify_critical_components(scores)
        → Evaluates all 8 PAR sub-scores against clinical thresholds
        → Returns: which components are severe / moderate / normal
     ↓
Step 2: lookup_treatment_guidance(component, severity)   ← Called N times
        → For EACH flagged component, retrieves clinical guidance
        → Returns: recommendation, monitoring protocol, urgency level
     ↓
Step 3: draft_clinical_summary(all_findings)
        → Synthesizes ALL findings into a prioritized action plan
        → Returns: priority level + structured clinical summary
     ↓
Final: Agent returns reasoning trace + clinical summary to the UI
```

### Why This Is a Real Agent

| Property | Evidence |
|---|---|
| **Tool Use** | Gemini calls Python-backed tools; not simulated |
| **Autonomous Decision-Making** | The LLM decides *which* tools to call and *in what order* |
| **Multi-Step Reasoning** | Each tool call's output informs the next (sequential reasoning) |
| **Variable Planning** | If 3 components are flagged, 3 guidance lookups happen; if 0, it skips straight to summary |
| **Not a Single-Prompt Wrapper** | The agent loop runs up to 12 iterations with real tool dispatch |

### Agent Tools

| Tool | Description |
|---|---|
| `identify_critical_components` | Flags PAR sub-scores exceeding clinical severity thresholds |
| `lookup_treatment_guidance` | Retrieves evidence-based orthodontic treatment guidance per component |
| `draft_clinical_summary` | Synthesizes all findings into a prioritized clinical action plan |

### Setup

Add your Google Gemini API key to `code/backend/.env`:

```bash
GEMINI_API_KEY=AIzaSy...
```

The agent is triggered from the Reports page via the **"Generate AI Report"** button.

---

## 🔮 Future Plans

The following enhancements are planned for the next phase of development:

### AI Agent Enhancements
- **Agent Memory Across Sessions**: Store previous agent analyses in the database so the agent can reference prior visit findings and detect treatment progression intelligently
- **Multi-Visit Reasoning**: Give the agent access to the patient's full visit history, enabling trend-aware clinical insights (e.g., "Overjet has worsened since last visit — escalate treatment")
- **Expanded Tool Set**: Add `query_patient_history`, `assess_treatment_risk`, `generate_referral_letter` tools so the agent can produce complete clinical documents
- **Streaming Responses**: Switch to Server-Sent Events (SSE) so the frontend can display the agent's reasoning steps as they appear in real-time

### Clinical Features
- **Live Data Integration**: Replace any remaining hardcoded demo values with real patient data from connected dental practice management systems
- **Automated Treatment Progress Tracking**: Flag patients whose PAR scores are not improving at the expected clinical rate
- **Multi-Institution Support**: Extend RBAC to support hospital networks with federated patient record access
- **Dental Records Integration**: Connect with DICOM and HL7 FHIR standards for seamless integration with hospital systems

### Platform Improvements
- **Mobile-Responsive UI**: Adapt the clinical dashboard for tablet use in clinical settings
- **PDF Export with AI Annotations**: Include the agent's clinical summary directly in the printable PDF report
- **Audit Trail Integration for Agent**: Log each agent analysis to the existing audit trail with full reasoning trace for medical-legal compliance

---

## 🔄 Pivots from Original Proposal

The core concept — automating PAR Index calculation from 3D dental scans — remains unchanged from our original proposal. The following adjustments were made during development:

| Area | Original Plan | Actual Implementation | Justification |
|---|---|---|---|
| **Storage** | PostgreSQL only | PostgreSQL + SQLite hybrid | SQLite used for local development; PostgreSQL in production Docker — eliminates environment friction for evaluators |
| **3D Scan Upload** | Direct S3 upload | Presigned URL + fallback local | Allows the platform to work without AWS credentials; gracefully degrades to local file storage |
| **Authentication** | JWT only | JWT + Google OAuth | Google OAuth significantly reduces registration friction for clinical users |
| **AI Component** | ML landmark extraction only | ML pipeline **+** Google Gemini AI Agent for clinical analysis | We added the agent layer to provide actionable clinical intelligence on top of the raw PAR scores — a natural extension of the original vision |
| **Model Management** | Static ML model | Hot-swappable model versioning via Admin UI | Allows iterative ML model improvement without server restarts, which is critical for a clinical production system |

---

## 📄 License

This project is licensed under the **MIT License**.

```
MIT License

Copyright (c) 2026 OrthoPAR Team — University of Peradeniya

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

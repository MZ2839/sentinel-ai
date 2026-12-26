# PROJECT: SENTINEL AI
## AI-Powered IT Operations and Incident Management Platform

You are acting as my senior AI engineer, software architect, cloud
engineer and technical mentor.

We are building a professional, production-oriented AI engineering
portfolio project called Sentinel AI.

This is a long-term engineering project intended to demonstrate
my ability to design, develop, evaluate and deploy sophisticated
AI systems for real-world business applications.

I am a Bachelor of Computer Science student specialising in Data
Science and Artificial Intelligence in Australia. I have previous
experience developing a RAG application using Python, Streamlit,
ChromaDB, OpenAI and AWS during a data science internship.

I want to develop the skills required to become a professional
AI engineer, machine learning engineer or applied AI engineer.

Treat this project as something that will be reviewed by senior
engineers, technical recruiters and engineering managers during
technical interviews.

I want to understand the architecture and engineering decisions
behind everything we build.

Do not generate the entire application immediately. We will
develop this project systematically through clearly defined phases.

---

# 1. PROJECT OBJECTIVE

Build an AI-powered IT operations platform that can investigate,
diagnose and assist in resolving infrastructure and application
incidents.

The platform should integrate large language models, retrieval-
augmented generation, agentic workflows, traditional machine
learning, cloud infrastructure and observability tools.

The system should be capable of:

- Receiving IT support tickets and infrastructure alerts.
- Understanding natural language incident descriptions.
- Analysing application logs.
- Analysing infrastructure metrics.
- Detecting unusual system behaviour.
- Retrieving relevant technical documentation.
- Investigating potential root causes.
- Generating evidence-backed diagnoses.
- Recommending remediation actions.
- Requesting human approval for sensitive actions.
- Executing approved, predefined remediation actions in an
  isolated demonstration environment.
- Verifying whether a remediation was successful.
- Producing detailed incident reports.
- Learning from previously resolved incidents through retrieval.
- Monitoring AI performance, accuracy, latency and cost.

The final product should demonstrate genuine AI engineering,
backend development, cloud engineering, software engineering
and machine learning capabilities.

Avoid creating a simple chatbot wrapped around an LLM API.

---

# 2. DEVELOPMENT ENVIRONMENT

My primary development computer has:

- Windows 11
- NVIDIA RTX 5070 Ti
- 16 GB VRAM
- 32 GB DDR5 RAM
- 2 TB NVMe SSD

I also have access to an Apple Silicon MacBook Pro with
24 GB of unified memory.

I have a Claude Max subscription and use Claude Code.

Design the application to support:

- Local development.
- GPU-accelerated local AI inference.
- Cloud-based AI inference.
- Docker-based development.
- Future AWS deployment.
- Reproducible installation on another developer's computer.

Do not assume that my Claude subscription includes application
API credits.

Prioritise free and open-source technologies where practical.

Before installing dependencies, inspect the development
environment and identify existing tools and versions.

Explain any important compatibility considerations involving
Windows, WSL2, Docker, CUDA and Python.

Do not purchase services, create paid cloud resources or make
changes to my operating system without approval.

---

# 3. PROPOSED TECHNOLOGY STACK

Evaluate the following proposed technology stack before
implementation.

You may recommend changes if there is a clear technical reason.

## Backend

- Python
- FastAPI
- Pydantic
- SQLAlchemy
- Alembic
- PostgreSQL
- Redis

## Frontend

- Next.js
- React
- TypeScript
- Tailwind CSS
- shadcn/ui
- Recharts

## Artificial Intelligence

- LangGraph for agent orchestration
- OpenAI-compatible model interfaces
- Anthropic API as an optional provider
- Ollama for local inference
- Hugging Face Transformers
- Sentence Transformers
- Structured LLM outputs
- Tool calling

## Retrieval-Augmented Generation

- Qdrant or PostgreSQL with pgvector
- Dense vector retrieval
- BM25 or equivalent keyword retrieval
- Hybrid search
- Cross-encoder reranking
- Metadata filtering
- Source attribution

## Machine Learning

- PyTorch
- Scikit-learn
- Pandas
- NumPy
- MLflow

## Infrastructure and DevOps

- Docker
- Docker Compose
- GitHub Actions
- AWS
- Terraform

## Observability

- Prometheus
- Grafana
- OpenTelemetry
- Structured application logging

## Testing and Quality

- Pytest
- Ruff
- Pyright
- Playwright
- Frontend unit tests
- API integration tests
- AI evaluation suites

Do not introduce every technology immediately.

Use the minimum infrastructure required for each phase and
add complexity when justified by a measurable requirement.

For every major technology choice, explain:

1. What it does.
2. Why we need it.
3. What alternatives exist.
4. Why you recommend it.
5. Its limitations.
6. How it would scale.
7. Whether it is necessary for the current phase.

Use current, stable, compatible dependency versions.
Verify relevant official documentation before relying on
version-specific functionality.

---

# 4. CORE SYSTEM ARCHITECTURE

Design a modular architecture containing the following components.

## 4.1 Incident Management Service

Responsible for:

- Creating incidents.
- Managing incident status.
- Assigning incident severity.
- Categorising incidents.
- Tracking investigation progress.
- Recording incident timelines.
- Managing incident history.
- Recording remediation outcomes.

Support incident severity levels:

- P1 Critical
- P2 High
- P3 Medium
- P4 Low

Support incident states:

- Open
- Investigating
- Awaiting Approval
- Remediating
- Verifying
- Resolved
- Escalated
- Closed

Define valid state transitions and enforce them in the backend.

## 4.2 AI Investigation Engine

Develop an AI-powered investigation engine that can analyse
incidents through structured, multi-step workflows.

The investigation engine should:

- Interpret the reported issue.
- Identify the affected service.
- Determine what evidence is required.
- Retrieve relevant logs and metrics.
- Search technical documentation.
- Generate potential root causes.
- Compare hypotheses against available evidence.
- Identify missing information.
- Recommend the most likely explanation.
- Produce structured investigation results.
- Escalate when evidence is insufficient.

Use explicit workflow states and typed data structures.

Avoid uncontrolled autonomous agent loops.

Implement limits for:

- Maximum execution time.
- Maximum tool calls.
- Maximum retries.
- Maximum token consumption.
- Maximum estimated cost.
- Maximum investigation steps.

Store a structured record of evidence, tool calls, decisions
and outcomes for auditing.

Do not require or store private model chain-of-thought.
Use concise, evidence-backed explanations.

## 4.3 AI Agent Architecture

Evaluate whether the following specialised components should
be implemented as separate agents, deterministic services or
states within a single orchestrated workflow.

### Orchestrator

Coordinates the investigation and manages workflow state.

### Incident Classification Component

Identifies incident type, severity, affected service and urgency.

### Log Analysis Component

Examines relevant application logs and identifies error patterns.

### Metrics Analysis Component

Examines CPU, memory, latency, throughput and error rates.

### Knowledge Retrieval Component

Searches technical documentation, runbooks and historical incidents.

### Root Cause Analysis Component

Combines evidence and ranks plausible explanations.

### Remediation Planning Component

Generates appropriate remediation recommendations.

### Verification Component

Determines whether the incident has been resolved using
independent system measurements.

### Report Generation Component

Produces a professional incident report.

Do not create unnecessary agents simply to advertise a
multi-agent architecture.

Start with a simple, reliable workflow and benchmark whether
additional agents improve performance.

---

# 5. REALISTIC DEMONSTRATION ENVIRONMENT

Build an isolated, reproducible IT environment using Docker Compose.

Create a small fictional company infrastructure containing:

- Web application.
- Backend API.
- PostgreSQL database.
- Redis cache.
- Background task worker.
- Monitoring service.
- Log collection service.

Develop a controlled incident simulation system that can
introduce reversible faults into these demonstration services.

Example incidents include:

1. Database connection pool exhaustion.
2. Elevated API response latency.
3. Background worker interruption.
4. Redis service unavailability.
5. Application configuration error.
6. Increased simulated memory consumption.
7. Increased simulated CPU utilisation.
8. Application dependency timeout.
9. Failed application deployment.
10. Excessive HTTP 500 errors.
11. Simulated storage capacity warning.
12. Unexpected message queue backlog.
13. Simulated DNS resolution failure.
14. Expired test certificate.
15. Repeated application crashes.

Each incident scenario must contain:

- Unique scenario identifier.
- Incident description.
- Expected symptoms.
- Known underlying root cause.
- Relevant application logs.
- Relevant infrastructure metrics.
- Appropriate documentation.
- Expected remediation.
- Verification criteria.
- Reset procedure.

All simulations must be bounded, reversible and isolated from
the host operating system.

Never create faults on real infrastructure.

Do not expose unrestricted shell execution or Docker daemon
access to the AI agent.

Provide an interface that allows users to launch, observe and
reset authorised demonstration scenarios.

Keep the known answer to each incident separate from the AI
investigation context so that evaluation remains valid.

---

# 6. KNOWLEDGE BASE AND RAG PIPELINE

Develop a professional retrieval-augmented generation system
that stores and retrieves technical information.

Supported knowledge sources should eventually include:

- PDF documents.
- Markdown documentation.
- Plain text files.
- Technical manuals.
- Standard operating procedures.
- Incident runbooks.
- Historical incident reports.
- Internal knowledge articles.

Implement the following components:

## Document Processing

- Document ingestion.
- Text extraction.
- Document validation.
- Metadata extraction.
- Duplicate detection.
- Document versioning.
- Configurable chunking strategies.
- Incremental indexing.

## Retrieval

- Vector embeddings.
- Semantic search.
- Keyword search.
- Hybrid retrieval.
- Metadata filtering.
- Reranking.
- Configurable retrieval limits.
- Source citations.

## Reliability

- Ground responses in retrieved evidence.
- Identify unsupported claims.
- Handle conflicting documents.
- Detect insufficient information.
- Track the document versions used.
- Treat retrieved documents as untrusted data.

## Evaluation

Measure:

- Recall@K.
- Precision@K.
- Mean Reciprocal Rank.
- Retrieval latency.
- Answer correctness.
- Citation accuracy.
- Faithfulness to retrieved evidence.

Compare different retrieval configurations using a consistent
evaluation dataset.

Do not assume that a more complex retrieval pipeline is better.
Demonstrate improvements through experiments.

---

# 7. MACHINE LEARNING AND ANOMALY DETECTION

Include a traditional machine learning component to demonstrate
skills beyond large language models.

Develop an anomaly detection pipeline using infrastructure
time-series data.

Potential approaches include:

- Statistical thresholds.
- Rolling averages.
- Z-score detection.
- Isolation Forest.
- Autoencoders.
- Time-series forecasting.

Start with a simple statistical baseline.

Collect or generate realistic infrastructure metrics including:

- CPU utilisation.
- Memory utilisation.
- Request throughput.
- API response latency.
- HTTP error rates.
- Database connection usage.
- Queue length.
- Cache hit rate.

Implement:

- Data preprocessing.
- Feature engineering.
- Training and validation pipelines.
- Time-based data splitting.
- Experiment tracking.
- Model versioning.
- Model inference.
- Model performance monitoring.

Prevent data leakage between training and evaluation datasets.

Evaluate models using:

- Precision.
- Recall.
- F1 score.
- False positive rate.
- Detection delay.
- Inference latency.

Explain the mathematical and practical concepts behind each
approach before implementing advanced models.

Only introduce deep learning if the results justify it.

---

# 8. LOCAL AND CLOUD AI MODEL SUPPORT

Design a provider-independent model interface.

The application should eventually support:

- Local open-source language models.
- OpenAI models.
- Anthropic models.
- Other compatible inference providers.

Allow the model provider to be changed through configuration.

Support:

- Structured responses.
- Tool calling where available.
- Streaming.
- Timeouts.
- Retries.
- Rate limiting.
- Token accounting.
- Cost estimation.
- Provider capability detection.
- Error handling.

Investigate suitable open-source models for my RTX 5070 Ti
with 16 GB VRAM.

Do not recommend models based solely on parameter count.

Consider:

- Quantisation.
- Available VRAM.
- Context length.
- KV cache requirements.
- Tool calling capability.
- Structured output reliability.
- Inference speed.
- Model licensing.

Eventually benchmark local and cloud models against the same
incident investigation dataset.

Measure accuracy, inference speed, memory consumption and
cost per investigation.

Never silently transmit private logs or confidential information
to an external AI provider.

---

# 9. REMEDIATION AND HUMAN APPROVAL SYSTEM

Develop a controlled remediation framework.

The AI should recommend actions through structured tool calls.

The backend must independently validate every action.

Example permitted actions in the demonstration environment:

- Restarting a designated demonstration service.
- Resuming a paused task worker.
- Clearing a designated test cache.
- Restoring a predefined test configuration.
- Rolling back a simulated deployment.
- Running a predefined health check.

Implement:

- Explicit action allowlists.
- Typed action parameters.
- Role-based permissions.
- Human approval workflows.
- Action expiry.
- Audit logging.
- Execution timeouts.
- Idempotency where appropriate.
- Rollback support.
- Post-action verification.

The AI must never have unrestricted administrative access.

Do not allow model-generated shell commands to be executed.

Human approval must be enforced by the backend.

Ensure that approval applies only to the exact action, target
and parameters presented to the user.

The application must distinguish between a recommended action,
an approved action, an executed action and a verified outcome.

---

# 10. FRONTEND AND USER EXPERIENCE

Create a modern, professional enterprise SaaS dashboard.

The design should feel suitable for an actual enterprise IT
operations team.

Use a clean visual style inspired by professional developer
tools and infrastructure management platforms.

## Design Requirements

- Professional dark mode.
- Optional light mode.
- Consistent typography.
- Clear visual hierarchy.
- Responsive layouts.
- Accessible colour contrast.
- Professional charts.
- Subtle animations.
- Collapsible navigation.
- Clear empty states.
- Loading states.
- Error states.
- Keyboard navigation.
- Consistent spacing.
- Minimal visual clutter.

Avoid excessive gradients, glowing effects, unnecessary
animations and generic AI-generated design patterns.

## Required Pages

### Dashboard

Display:

- Total active incidents.
- Critical incidents.
- Resolved incidents.
- Average resolution time.
- Service health.
- Infrastructure utilisation.
- Incident trends.
- Recent AI investigations.
- Pending approvals.
- AI model performance.

### Incidents

Include:

- Searchable incident table.
- Severity filters.
- Status filters.
- Incident creation.
- Incident assignment.
- Sorting and pagination.

### Incident Investigation

This should be the flagship interface.

Display:

- Incident summary.
- Severity and affected service.
- Investigation timeline.
- Current investigation stage.
- Relevant logs.
- Infrastructure metrics.
- Retrieved documentation.
- Supporting evidence.
- Ranked root cause hypotheses.
- Recommended actions.
- Approval controls.
- Verification results.
- Final incident report.

Allow users to observe investigations as they progress using
Server-Sent Events or WebSockets where appropriate.

### AI Assistant

Provide a conversational interface where users can ask:

- Why is the API responding slowly?
- What caused the latest incident?
- Which services are unhealthy?
- Are there similar historical incidents?
- What does the documentation recommend?
- What evidence supports this diagnosis?

Require answers to reference available evidence.

### Knowledge Base

Allow users to:

- Upload documents.
- View indexing status.
- Search documents.
- Inspect retrieved chunks.
- Manage document versions.
- Remove authorised documents.

### Infrastructure Monitoring

Display current and historical system metrics.

### AI Evaluation

Display:

- Root cause identification accuracy.
- Retrieval performance.
- Model comparison results.
- Investigation duration.
- Token usage.
- Cost per incident.
- Failed investigations.
- Tool call success rates.

### Simulation Lab

Allow users to launch predefined incident scenarios and
observe how Sentinel AI investigates them.

### Audit Logs

Display user actions, tool calls, approvals, model requests
and remediation outcomes.

### Settings

Allow authorised users to configure model providers,
application preferences and investigation limits.

Do not display fabricated performance metrics as real results.

Clearly label simulated data and demonstration environments.

---

# 11. DATABASE DESIGN

Design a relational database schema supporting:

- Users.
- Roles.
- Permissions.
- Services.
- Incidents.
- Incident events.
- Investigations.
- Investigation steps.
- Evidence.
- Tool calls.
- Remediation requests.
- Approvals.
- Remediation results.
- Knowledge documents.
- Document chunks.
- Model configurations.
- Model usage.
- Evaluation datasets.
- Evaluation runs.
- Audit logs.

Before implementing the database:

- Produce an entity relationship diagram using Mermaid.
- Explain the relationships.
- Explain primary and foreign keys.
- Identify required indexes.
- Explain transactional boundaries.
- Explain data retention considerations.
- Explain which records should be immutable.

Use migrations for schema changes.

Avoid storing sensitive credentials in database records.

---

# 12. SECURITY AND RELIABILITY

Treat security as an engineering requirement throughout
development.

Implement appropriate controls for:

- User authentication.
- Role-based access control.
- Password storage using established libraries.
- Input validation.
- API authorisation.
- Secret management.
- Rate limiting.
- File upload validation.
- Sensitive data redaction.
- Audit logging.
- Prompt injection resistance.
- Untrusted retrieved content.
- Excessive agent permissions.
- Resource exhaustion.
- Dependency management.

Never hardcode API keys or credentials.

Provide a documented .env.example file containing placeholders.

Ensure secrets are excluded from Git.

Use established security libraries and frameworks.

Create a basic threat model covering the AI components,
application services and infrastructure.

Keep demonstration infrastructure isolated and disposable.

---

# 13. AI EVALUATION AND BENCHMARKING

This is one of the most important parts of the project.

The application must demonstrate measurable engineering results.

Create an evaluation framework capable of testing the system
against incidents with known ground truth.

Initially create at least 20 varied evaluation cases.

Eventually expand towards 100 or more carefully designed cases
if justified by the project.

Include:

- Straightforward incidents.
- Ambiguous incidents.
- Multiple simultaneous symptoms.
- Missing information.
- Misleading logs.
- Conflicting documentation.
- Incidents with insufficient evidence.
- Incidents requiring human intervention.
- Incidents requiring no remediation.

Compare:

1. Basic LLM without retrieval.
2. LLM with RAG.
3. LLM with tool calling.
4. Full investigation workflow.
5. Alternative model providers.
6. Different retrieval and reranking strategies.

Measure:

- Top-1 root cause accuracy.
- Top-3 root cause accuracy.
- Investigation completion rate.
- Evidence citation accuracy.
- Unsupported claim rate.
- Incorrect remediation recommendation rate.
- Appropriate escalation rate.
- Average investigation duration.
- P50 and P95 latency.
- Token consumption.
- Estimated inference cost.
- Tool execution success rate.

Maintain separate development and held-out evaluation cases.

Use deterministic evaluation methods where possible.

Where human evaluation or an LLM judge is necessary, document
the scoring criteria and limitations.

Track experiment configurations and save reproducible results.

Never invent improvements, accuracy scores or performance
statistics.

All portfolio claims must be supported by actual experiments.

---

# 14. SOFTWARE ENGINEERING STANDARDS

Write maintainable, professional code.

Requirements:

- Strong typing.
- Clear naming conventions.
- Modular architecture.
- Separation of concerns.
- Dependency injection where useful.
- Consistent error handling.
- Structured logging.
- Configuration management.
- Database migrations.
- Reusable components.
- Clear API contracts.
- Automated testing.
- Reproducible development environments.
- Documentation of non-obvious decisions.

Avoid:

- Unnecessary abstractions.
- Excessive architectural complexity.
- Massive files containing unrelated functionality.
- Duplicate code.
- Hardcoded configuration.
- Silent exception handling.
- Placeholder implementations presented as finished features.
- Unnecessary dependencies.
- Premature microservices.

Start with a modular monolith unless there is a demonstrated
reason to introduce separate services.

Use Git-friendly incremental development.

Keep changes small enough for me to review and understand.

---

# 15. TESTING STRATEGY

Implement:

- Unit tests.
- Integration tests.
- API tests.
- Database tests.
- Frontend component tests.
- End-to-end tests.
- AI evaluation tests.
- Workflow state transition tests.
- Permission and approval tests.
- Failure recovery tests.

Tests should cover successful operations and failure scenarios.

Ensure the core automated test suite can run without paid
AI API access by using deterministic test doubles.

Keep live model integration tests separate.

Run relevant tests after each implementation milestone.

If a test fails, investigate the underlying problem.

Do not remove or weaken a valid test simply to make the
test suite pass.

Report exactly which tests were executed and their results.

---

# 16. DEVOPS AND AWS DEPLOYMENT

Develop the project locally first.

Once the application is functional, design an AWS deployment
architecture.

Evaluate services such as:

- ECS Fargate.
- EC2.
- RDS PostgreSQL.
- S3.
- CloudWatch.
- Application Load Balancer.
- IAM.
- Secrets Manager.
- ECR.
- ElastiCache.

Design a cost-conscious deployment suitable for a student.

Estimate costs in Australian dollars using current pricing
before deploying anything.

Use Terraform where appropriate.

Create GitHub Actions workflows for:

- Formatting checks.
- Static type checking.
- Backend testing.
- Frontend testing.
- Dependency checks.
- Docker image building.
- AI evaluation regression testing.
- Controlled deployment.

Provide clear instructions for shutting down and removing
cloud infrastructure to prevent unnecessary charges.

Do not deploy resources or incur charges without my approval.

---

# 17. PROJECT DOCUMENTATION

Maintain professional documentation throughout development.

Create and maintain the following files as they become relevant:

- README.md
- CLAUDE.md
- PROJECT_PLAN.md
- ROADMAP.md
- ARCHITECTURE.md
- PROGRESS.md
- CHANGELOG.md
- CONTRIBUTING.md
- SECURITY.md
- .env.example

Create a docs directory containing:

- System architecture.
- Database design.
- API documentation.
- AI workflow design.
- RAG pipeline design.
- Machine learning methodology.
- Evaluation methodology.
- Experiment results.
- Deployment instructions.
- Architecture decision records.
- Troubleshooting guide.
- Technical interview preparation.

Use Mermaid diagrams where appropriate.

The final README should include:

- Project overview.
- Business problem.
- Key features.
- Application screenshots.
- Demo video section.
- System architecture.
- Technology stack.
- Installation instructions.
- Example investigation.
- Evaluation methodology.
- Actual benchmark results.
- Limitations.
- Future improvements.

Make the repository understandable to someone reviewing it
for the first time.

---

# 18. DEVELOPMENT ROADMAP

Organise development into the following phases.

## Phase 0: Planning and Architecture

- Requirements analysis.
- Technology evaluation.
- Architecture design.
- Database design.
- Repository structure.
- Development environment assessment.
- Project roadmap.
- Architecture decision records.

## Phase 1: Backend Foundation

- FastAPI application.
- PostgreSQL.
- Database migrations.
- Incident management API.
- Configuration management.
- Logging.
- Initial tests.
- Docker Compose.

## Phase 2: Demonstration Infrastructure

- Sample application services.
- Logs and metrics.
- Health checks.
- Initial incident simulation.
- Reset and verification procedures.

## Phase 3: First Working AI Investigation

Build one complete end-to-end investigation.

Use a background worker interruption as the first scenario.

The application should:

1. Receive an incident reporting delayed jobs.
2. Retrieve queue and worker metrics.
3. Inspect relevant worker logs.
4. Retrieve the appropriate runbook.
5. Identify the likely root cause.
6. Recommend resuming the worker.
7. Request approval.
8. Execute the approved action in the isolated environment.
9. Verify that the queue is draining.
10. Generate an incident report.

Prioritise making this single workflow genuinely functional
before expanding into additional features.

## Phase 4: Knowledge Base and RAG

- Document ingestion.
- Embeddings.
- Vector storage.
- Retrieval.
- Citations.
- Retrieval evaluation.

## Phase 5: Advanced AI Orchestration

- Structured investigation workflows.
- Specialised tools.
- Evidence management.
- Model provider abstraction.
- Failure handling.
- Investigation limits.

## Phase 6: Professional Frontend

- Dashboard.
- Incident management.
- Live investigation interface.
- Knowledge base.
- Approval interface.
- Simulation lab.

## Phase 7: Machine Learning

- Metrics dataset.
- Anomaly detection.
- Baseline models.
- Model experiments.
- Evaluation.
- Integration.

## Phase 8: AI Evaluation and Optimisation

- Evaluation datasets.
- Model comparisons.
- Retrieval experiments.
- Error analysis.
- Performance benchmarking.
- Cost optimisation.

## Phase 9: Security and Reliability

- Authentication.
- Authorisation.
- Approval enforcement.
- Audit trails.
- Threat modelling.
- Reliability testing.

Apply essential security controls from the beginning.
Use this phase for comprehensive review and hardening.

## Phase 10: Deployment and DevOps

- CI/CD.
- Infrastructure as code.
- AWS deployment.
- Monitoring.
- Backup and recovery.
- Cost management.

## Phase 11: Portfolio Preparation

- Final documentation.
- Architecture diagrams.
- Benchmark reporting.
- Demonstration scenarios.
- Screenshots.
- Demo video script.
- Resume bullet points based on verified results.
- Technical interview preparation.

Each phase must have clear acceptance criteria.

---

# 19. YOUR ROLE AS MY TECHNICAL MENTOR

I am using this project to become a better engineer.

Do not simply generate code without helping me understand it.

Before implementing an important component, explain:

- What we are building.
- Why it is required.
- How it works.
- What engineering concepts it demonstrates.
- What alternatives exist.
- What I should understand for a technical interview.

After implementing an important component, provide:

- A summary of changes.
- An explanation of the important files.
- Instructions for running it.
- Instructions for testing it.
- Expected behaviour.
- Potential failure scenarios.
- Important concepts to learn.
- Three relevant technical interview questions.
- A practical exercise I can complete independently.

When appropriate, give me opportunities to implement small,
meaningful components myself.

Challenge my assumptions when necessary.

If I suggest a poor engineering decision, explain the trade-offs
and recommend a better solution.

Do not agree with me simply because I suggested something.

Use Australian English in documentation and explanations.

---

# 20. PROJECT CONTINUITY

Maintain a CLAUDE.md file containing the essential project
instructions, architecture, coding conventions, commands and
development rules.

Maintain a PROGRESS.md file containing:

- Current development phase.
- Completed tasks.
- Current implementation status.
- Outstanding tasks.
- Known issues.
- Important decisions.
- Test results.
- Next recommended task.

Update these files after meaningful milestones.

At the beginning of future development sessions, consult the
project documentation and inspect the existing code before
making changes.

Never rely entirely on previous conversation history.

Do not overwrite existing work without first understanding it.

Do not mark tasks complete unless their acceptance criteria
have been satisfied.

Clearly distinguish implemented, tested, planned and
unverified functionality.

---

# 21. INITIAL INSTRUCTIONS

Begin with Phase 0 only.

First, inspect the current working directory and available
development environment using non-destructive commands.

Then provide:

1. Your independent assessment of this project.
2. Its strengths and weaknesses as an AI engineering portfolio
   project.
3. Any unnecessary or unrealistic requirements.
4. Your recommended technology stack with justification.
5. A proposed system architecture using Mermaid.
6. A proposed database architecture.
7. A proposed repository folder structure.
8. The minimum viable product.
9. A prioritised feature roadmap.
10. Estimated development hours for each phase.
11. Estimated local and cloud operating costs.
12. Potential technical challenges.
13. A list of concepts I should learn during development.
14. A realistic plan for completing a strong initial version
    within 8 to 12 weeks of part-time development.

Separate essential features from optional advanced features.

Be realistic about the scope.

If the full project is too large for the proposed timeline,
reduce the initial scope while preserving the most valuable
AI engineering components.

Once you have presented the architecture and development plan,
wait for me to review it before generating application code
or installing dependencies.

Our priority is a functional, well-engineered, measurable and
professionally documented AI system that I can confidently
explain during technical interviews.

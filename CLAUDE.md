\# Academic Intelligence Platform

\## Project Context and Development Guidelines



\### 1. Project Overview



We are developing a local AI-assisted academic research, analysis, and auditing platform.



The application will help users:

\- Search academic literature.

\- Upload and analyze academic PDF documents.

\- Check academic formatting and APA 7 standards.

\- Verify citations, references, and DOI information.

\- Perform AI-assisted text analysis.

\- Evaluate academic reliability through an explainable risk map.



The main original feature is the \*\*Academic Reliability and Risk Map\*\*.



The application will run locally on Windows.



\### 2. Approved Technology Stack



\- Python 3.12

\- Streamlit

\- SQLite

\- SQLAlchemy

\- PyMuPDF

\- Pandas

\- Plotly

\- Pydantic

\- Pytest

\- OpenAlex API

\- Crossref API



Additional dependencies must be justified before being introduced.



\### 3. Approved Project Decisions



\- Technology: Python + Streamlit

\- Scope: Balanced

\- Execution: Local

\- Original feature: Academic Reliability and Risk Map

\- Project name: Academic Intelligence Platform (temporary name)



\### 4. Main Modules



1\. Academic Literature Search

2\. PDF and Document Analysis

3\. Academic Standards and APA 7 Auditing

4\. Citation and Bibliography Verification

5\. AI-Assisted Text Analysis

6\. Academic Reliability and Risk Mapping



The Risk Mapping module must combine findings from the other modules.



Risk scores must be explainable and based on actual findings. Do not generate arbitrary scores using an LLM.



AI-generated analysis must not be presented as definitive proof of plagiarism, AI usage, or academic misconduct.



Missing DOI information does not automatically mean a reference is fake.



\### 5. Team Roles and Responsibilities



\*\*Claude - Main Developer\*\*

\- Design and implement the application.

\- Create and maintain the project structure.

\- Write application code.

\- Integrate APIs and dependencies.

\- Run tests and fix implementation errors.

\- Maintain technical documentation.

\- Report completed work and known limitations.



\*\*ChatGPT - Technical Reviewer\*\*

\- Review architecture and implementation decisions.

\- Evaluate code quality and modularity.

\- Identify bugs, security issues, and unnecessary complexity.

\- Review test coverage and integration.

\- Suggest corrections and improvements.

\- Help keep development aligned with project requirements.



\*\*User - Project Owner\*\*

\- Approve architecture and major technical decisions.

\- Decide feature scope and priorities.

\- Review progress.

\- Give final approval for significant changes.



ChatGPT and Claude work as separate tools. Do not assume that ChatGPT can automatically see Claude's conversations or local file changes. The user will share relevant outputs between them.



\### 6. Development Rules



\- Do not implement unapproved features.

\- Do not overengineer the application.

\- Prefer modular, readable, maintainable code.

\- Avoid unnecessary placeholder files and empty modules.

\- Do not delete or overwrite existing files without explicit approval.

\- Do not install unnecessary dependencies.

\- Do not expose API keys or secrets.

\- Keep `.env`, uploaded PDFs, databases, and private user data out of Git.

\- Maintain a useful `.gitignore`.

\- Validate external API responses.

\- Handle network failures and missing data gracefully.

\- Write tests for important business logic.

\- Do not claim a feature works unless it has been tested.



\### 7. Data Privacy and Security



The application is local-first, but external services such as OpenAlex, Crossref, and cloud AI providers may require internet access.



Never send uploaded academic documents to an external AI provider without making this behavior clear to the user.



API keys must be stored in environment variables, not hardcoded.



\### 8. Delivery Target



\- Alpha version: January 8, 2027

\- Final delivery: January 11, 2027

\- Live presentation: January 12, 2027



Prioritize a reliable, demonstrable Alpha version over a large number of incomplete features.



\### 9. Current Development Stage



We are currently in \*\*Stage 1: Architecture and Project Planning\*\*.



The immediate task is to:

\- Inspect the selected project directory.

\- Propose the project structure.

\- Design the initial database entities and relationships.

\- Define module communication.

\- Plan Streamlit navigation.

\- Identify dependencies and technical risks.

\- Prepare a realistic Alpha development roadmap.



\*\*Do not create project files, install packages, or implement code yet.\*\*



First submit the architecture proposal for review. Wait for the user's approval before proceeding.


<!-- Use this file to provide workspace-specific custom instructions to Copilot. For more details, visit https://code.visualstudio.com/docs/copilot/copilot-customization#_use-a-githubcopilotinstructionsmd-file -->
- [x] Verify that the copilot-instructions.md file in the .github directory is created.
- [x] Clarify Project Requirements
- [x] Scaffold the Project
- [x] Customize the Project
- [x] Install Required Extensions
- [x] Compile the Project
- [x] Create and Run Task
- [x] Launch the Project
- [x] Ensure Documentation is Complete

Project conventions:
- This is a Python 3.11+ CLI/batch application, not a web application.
- Keep ingestion resilient: one failed source or job must not stop the batch.
- Preserve deterministic hard-reject scoring; Ollama may explain but should not silently change the score.
- Store state in SQLite and persisted Kubernetes volumes only.
- Use Markdown or PDF outputs; do not fabricate CV facts.

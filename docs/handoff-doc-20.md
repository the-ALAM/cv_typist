**CV Typist Summary (Handoff Document)**  

### **Overview**  
CV Typist is a tool that automates resume creation by tailoring content to specific job descriptions (JDs) using AI and templates. It reduces manual effort by curating experiences, optimizing layouts, and generating PDFs with minimal user input. The system supports both AI-driven customization (via LLMs) and non-AI prioritization, with a layered architecture for modularity and testability.

---

### **Key Features**  
1. **AI-Driven Customization**:  
   - Uses LLMs (via `litellm`) to rank experiences against JDs, rephrase bullets, and generate summaries/cover letters.  
   - Agents like `SelectionAgent`, `BulletEnhancer`, and `GapAnalysisAgent` handle specific tasks.  

2. **Template Rendering**:  
   - Jinja2 + Typst-py for PDF generation, with strict template injection safety via `| te` filters.  

3. **Layout Optimization**:  
   - Heuristic algorithms adjust margins, fonts, and section prioritization to fit page limits.  

4. **Modes of Operation**:  
   - **Basic**: Direct rendering from a YAML master resume (no AI).  
   - **AI-Enhanced**: Uses JDs for experience selection and optimization.  
   - **Agentic Loop**: AI-guided iterative adjustments (e.g., bullet rewriting, layout tuning).  

5. **API & CLI Support**:  
   - CLI commands for resume generation, ingestion (PDF → YAML), and configuration.  
   - FastAPI endpoints for web integration (e.g., `/generate`, `/tailor`).  

---

### **Architecture Highlights**  
- **Tech Stack**: Python 3.12+, FastAPI, Jinja2, Typst-py, Pydantic, litellm.  
- **Layered Design**:  
  - `domain/`: Immutable data models (no external dependencies).  
  - `application/`: Business logic using domain objects.  
  - `infra/`: External integrations (LLMs, PDF parsing).  
- **Design Patterns**: Ports & Adapters, Immutable State, Agentic Loop.  

---

### **Current Status**  
- ✅ Production-ready with 218+ passing tests.  
- ✅ Supports CLI, API, and YAML/JSON config files.  
- ✅ Requires:  
  - LLM API key (e.g., OpenAI/Anthropic).  
  - Typst installed for PDF rendering.  

---

### **Critical Considerations**  
1. **Dependencies**:  
   - LLM API keys for AI features.  
   - Typst (via `typst-py`) for PDF compilation.  

2. **Security**:  
   - Always use `| te` filter in Jinja templates to prevent code injection.  

3. **Performance**:  
   - Avoid circular dependencies between agents (e.g., `BulletEnhancer` ↔ `SectionOrderer`).  
   - Use `tempfile.TemporaryDirectory()` for cleanup.  

4. **Error Handling**:  
   - Gracefully degrade to non-AI prioritization if LLMs fail.  

---

### **Usage Example**  
```bash
# Generate AI-enhanced resume with JD
uv run python -m src.entrypoints.cli generate \
  --master data/master.yaml \
  --config data/config.yaml \
  --jd job_description.txt \
  --output output/resume.pdf
```

---

This system is ready for immediate use but requires attention to LLM dependencies and template injection safety. Let the agent know if they need help with specific agents (e.g., `GapAnalysisAgent`) or integration steps.

# TODO
- [x] - theres a big misalignment here there should be a config, a master experience list, a job description list and the optional chosen experience items list. the master experience list has all i have done and the job description has the requirements of the job, and the config has the constraints and the flags, and the chosen experience items list is the output of the selection phase which is based on the master experience list.
- [x] - add to phase 3 an agentic component that reviews the generated template and decide on the best heuristic adjustment to make based on the constraints and the content of the CV, instead of following a fixed order of adjustments.
For example, if the CV is just slightly over the page limit, it might choose to rephrase a few bullets instead of reducing font size or margins, which could make the CV look cramped.
and also make it directly edit the template to remove or rephrase content instead of just outputting a filtered list of experience IDs. This way, the AI can make more nuanced adjustments to the CV content while ensuring it meets the constraints.
2026-07-19 will need to create claude.md integrate .memory/ and appropriate from the ECC template as much as i can
2026-07-19 backlog tasks created for multi-provider LLM, Web UI, progress feedback, caching, real-time preview
2026-07-19 will need a way to give feedback, reiterate and learn from each generation and submitted jobs and their descriptions
2026-07-19 Post-Render QA Agent
2026-07-19 Interview Prep Agent
2026-07-19 Application Tracker Agent - Track which JDs have been applied to, with which CV variant, and outcomes
2026-07-21 use NarayaRouter 1 million tokens per day
2026-08-03 expose it as an mcp server with tools and workflows to be added to any client
2026-09-02 tech debt review, archeticture and modularity

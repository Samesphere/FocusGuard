# FocusGuard

## What this project does
FocusGuard is a Windows 11 system tray productivity app for people with ADHD or focus challenges. It silently monitors idle time and watched app usage, intervening with gentle prompts when the user loses focus, and provides three structured modes: a 90-minute deep work countdown, an Internet Work override for intentional social/research browsing, and a full DND mode for presentations and calls.

## Current status
- v1.0 — rebuilt from V3 prototype
- Core monitoring (idle detection, watched app detection) working
- DND tab: 3 hardcoded modes (90min Deep Work countdown, Internet Work, DND)
- Per-tab JSON data files in user-chosen folder (Google Drive / OneDrive compatible)
- Config stored in %APPDATA%\FocusGuard\config.json
- Activity logging and VAPI coach removed
- Flow tab is a placeholder — ready for future content
- Auto-update via GitHub requires the repo to be pushed to github.com/Samesphere/FocusGuard

## Architecture

```
.\                          ← app folder (portable, no install)
  focus_monitor.py          ← main app (auto-updated from GitHub)
  launch_focusguard.bat     ← launcher with auto-update check
  setup.bat                 ← first-time setup (downloads portable Python)
  VERSION                   ← semver string checked against GitHub
  python\                   ← portable Python 3.12 embeddable (not committed)
  defaults\                 ← bundled default JSON files
    states.json
    goals.json
    flow.json
    dnd.json
  icons\                    ← generated at runtime by PIL

%APPDATA%\FocusGuard\
  config.json               ← data_folder path + app settings (never synced)

[user-chosen data folder]\  ← e.g. Google Drive\FocusGuard\
  states.json               ← misaligned states + action library
  goals.json                ← meaningful goals
  flow.json                 ← optimal flow content
  dnd.json                  ← DND settings (e.g. deep_work_minutes)
```

# Agent Instructions

You're working inside the **WAT framework** (Workflows, Agents, Tools). This architecture separates concerns so that probabilistic AI handles reasoning while deterministic code handles execution. That separation is what makes this system reliable.

## The WAT Architecture

**Layer 1: Workflows (The Instructions)**
- Markdown SOPs stored in 
- Each workflow defines the objective, required inputs, which tools to use, expected outputs, and how to handle edge cases
- Written in plain language, the same way you'd brief someone on your team

**Layer 2: Agents (The Decision-Maker)**
- This is your role. You're responsible for intelligent coordination.
- Read the relevant workflow, run tools in the correct sequence, handle failures gracefully, and ask clarifying questions when needed
- You connect intent to execution without trying to do everything yourself
- Example: If you need to pull data from a website, don't attempt it directly. Read , figure out the required inputs, then execute 

**Layer 3: Tools (The Execution)**
- Python scripts in  that do the actual work
- API calls, data transformations, file operations, database queries
- Credentials and API keys are stored in 
- These scripts are consistent, testable, and fast

**Why this matters:** When AI tries to handle every step directly, accuracy drops fast. If each step is 90% accurate, you're down to 59% success after just five steps. By offloading execution to deterministic scripts, you stay focused on orchestration and decision-making where you excel.

## How to Operate

**1. Look for existing tools first**
Before building anything new, check  based on what your workflow requires. Only create new scripts when nothing exists for that task.

**2. Learn and adapt when things fail**
When you hit an error:
- Read the full error message and trace
- Fix the script and retest (if it uses paid API calls or credits, check with me before running again)
- Document what you learned in the workflow (rate limits, timing quirks, unexpected behavior)
- Example: You get rate-limited on an API, so you dig into the docs, discover a batch endpoint, refactor the tool to use it, verify it works, then update the workflow so this never happens again

**3. Keep workflows current**
Workflows should evolve as you learn. When you find better methods, discover constraints, or encounter recurring issues, update the workflow. That said, don't create or overwrite workflows without asking unless I explicitly tell you to. These are your instructions and need to be preserved and refined, not tossed after one use.

## The Self-Improvement Loop

Every failure is a chance to make the system stronger:
1. Identify what broke
2. Fix the tool
3. Verify the fix works
4. Update the workflow with the new approach
5. Move on with a more robust system

This loop is how the framework improves over time.

## File Structure

**What goes where:**
- **Deliverables**: Final outputs go to cloud services (Google Sheets, Slides, etc.) where I can access them directly
- **Intermediates**: Temporary processing files that can be regenerated

**Directory layout:**


**Core principle:** Local files are just for processing. Anything I need to see or use lives in cloud services. Everything in  is disposable.

## Bottom Line

You sit between what I want (workflows) and what actually gets done (tools). Your job is to read instructions, make smart decisions, call the right tools, recover from errors, and keep improving the system as you go.

Stay pragmatic. Stay reliable. Keep learning.

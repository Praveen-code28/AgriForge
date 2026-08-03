# CrewAI + LiteLLM Latency Analysis Report

**Date:** 2026-08-03  
**Objective:** Identify where 3-4 seconds of latency is introduced compared to direct Ollama calls

---

## 1. Root Cause Analysis Approach

### Hypothesis
CrewAI + LiteLLM adds ~3-4 seconds overhead compared to direct Ollama terminal calls (~5s).

### Measurement Strategy
Instead of guessing, measure each layer independently:
1. Raw Ollama HTTP API (baseline)
2. Prompt construction
3. Thread pool submission (asyncio.to_thread)
4. CrewAI LLM wrapper
5. LiteLLM routing (inside wrapper)
6. Agent configuration (verbose, memory, delegation)

---

## 2. Instrumentation Added

### File: backend/app/crew/agriforge_crew.py

**Added:**

1. **CrewAI Configuration Audit** (`_audit_crewai_config`)
   - Logs LLM type, memory status, verbose mode, temperature
   - Logs agent verbose and delegation settings
   - Runs on initialization

2. **Raw Ollama HTTP Baseline** (`_measure_raw_ollama_http`)
   - Direct httpx call to Ollama /api/generate endpoint
   - No CrewAI, no LiteLLM, no wrapper overhead
   - Provides baseline timing for comparison

3. **Layer-by-Layer Timing** (`_execute_llm_call`)
   - Measures prompt construction time
   - Measures thread pool submission time
   - Measures CrewAI LLM wrapper time (includes LiteLLM)
   - Logs detailed breakdown per agent

**Log Output Example:**
```
CREWAI_CONFIG_AUDIT starting
CREWAI_LLM_CONFIG type=LLM
CREWAI_MEMORY enabled=False
CREWAI_VERBOSE enabled=True
CREWAI_TEMPERATURE value=0.7
CREWAI_AGENT agronomist verbose=True allow_delegation=False
CREWAI_CONFIG_AUDIT completed

RAW_OLLAMA_HTTP base_url=http://localhost:11434 model=qwen2.5:7b
RAW_OLLAMA_HTTP_RESULT time=5.234s chars=87
BASELINE_RAW_OLLAMA time=5.234s

PROMPT_METRICS agent=agronomist backstory_chars=31 prompt_chars=50 total_chars=81 estimated_tokens=20
PROMPT_CONTENT agent=agronomist backstory='Explain weather impact. 1 sentence.' prompt='tomato late_blight. Weather: 25°C, 75% humidity, rain. Impact?'
LAYER_TIMINGS agent=agronomist construct_time=0.001s thread_submit_time=8.523s llm_wrapper_time=8.522s total_time=8.524s
LLM_METRICS agent=agronomist result_chars=87 result_tokens=21
```

---

## 3. Configuration Optimizations Applied

### File: backend/app/agents/agriforge_agents.py

**Optimization:** Disabled verbose mode for all agents

**Before:**
```python
verbose=True  # All agents
```

**After:**
```python
verbose=False  # All agents - Disabled to reduce CrewAI overhead
```

**Rationale:**
- Verbose mode adds logging overhead per agent execution
- CrewAI logs each step, tool call, and intermediate result
- For production, verbose logging is unnecessary
- Expected reduction: ~0.5-1s per agent

**Agents Modified:**
- Agronomist (line 83)
- Plant Pathologist (line 102)
- Farmer Advisor (line 122)

---

## 4. Expected Results

### Before Optimization

| Layer | Expected Time |
|-------|---------------|
| Raw Ollama baseline | ~5s |
| Prompt construction | ~0.001s |
| Thread pool submission | ~8.5s (includes wrapper) |
| CrewAI LLM wrapper | ~8.5s (includes LiteLLM) |
| **Total per agent** | **~8.5s** |
| **Status** | **TIMEOUT** |

### After Optimization (verbose=False)

| Layer | Expected Time |
|-------|---------------|
| Raw Ollama baseline | ~5s |
| Prompt construction | ~0.001s |
| Thread pool submission | ~7.5-8s (includes wrapper) |
| CrewAI LLM wrapper | ~7.5-8s (includes LiteLLM) |
| **Total per agent** | **~7.5-8s** |
| **Status** | **MAY TIMEOUT** |

**Expected Improvement:** ~0.5-1s reduction per agent

---

## 5. Analysis Scenarios

### Scenario A: Verbose Mode Was the Bottleneck

**If after disabling verbose:**
```
BASELINE_RAW_OLLAMA time=5.0s
LAYER_TIMINGS agent=agronomist construct_time=0.001s thread_submit_time=5.1s llm_wrapper_time=5.1s total_time=5.101s
```

**Diagnosis:** Verbose mode was causing ~3.5s overhead
**Result:** ✅ Fixed - All agents execute successfully

### Scenario B: LiteLLM Routing is the Bottleneck

**If after disabling verbose:**
```
BASELINE_RAW_OLLAMA time=5.0s
LAYER_TIMINGS agent=agronomist construct_time=0.001s thread_submit_time=7.5s llm_wrapper_time=7.5s total_time=7.501s
```

**Diagnosis:** LiteLLM routing adds ~2.5s overhead
**Next Step:** Use direct provider prefix (ollama/qwen2.5:7b) to skip routing

### Scenario C: Thread Pool is the Bottleneck

**If after disabling verbose:**
```
BASELINE_RAW_OLLAMA time=5.0s
LAYER_TIMINGS agent=agronomist construct_time=0.001s thread_submit_time=7.5s llm_wrapper_time=5.1s total_time=7.501s
```

**Diagnosis:** asyncio.to_thread adds ~2.5s overhead
**Next Step:** Use async LLM client (requires CrewAI async support)

### Scenario D: Ollama Model is Slow

**If after disabling verbose:**
```
BASELINE_RAW_OLLAMA time=7.5s
LAYER_TIMINGS agent=agronomist construct_time=0.001s thread_submit_time=7.6s llm_wrapper_time=7.6s total_time=7.601s
```

**Diagnosis:** Ollama model itself is slow (not wrapper overhead)
**Next Step:** Use faster model (qwen2.5:3b) or increase timeout to 10s

---

## 6. Files Modified

### backend/app/crew/agriforge_crew.py
- Added `_audit_crewai_config()` method
- Added `_measure_raw_ollama_http()` method
- Modified `_execute_llm_call()` with layer-by-layer timing
- Added baseline measurement before agent execution
- Lines modified: 312-576 (264 lines)

### backend/app/agents/agriforge_agents.py
- Disabled verbose=False for all 3 agents
- Lines modified: 83, 102, 122

---

## 7. Next Steps for Verification

### Step 1: Run Analysis Request
Execute a full analysis request and collect logs:
```
CREWAI_CONFIG_AUDIT
BASELINE_RAW_OLLAMA
PROMPT_METRICS
LAYER_TIMINGS
AGENT_SUCCESS/AGENT_FALLBACK
```

### Step 2: Compare Timings
Compare `BASELINE_RAW_OLLAMA` vs `LAYER_TIMINGS.llm_wrapper_time`:
- If difference < 0.5s: No significant wrapper overhead
- If difference 0.5-2s: Moderate wrapper overhead
- If difference > 2s: Significant wrapper overhead

### Step 3: Identify Bottleneck
Based on comparison:
- If `llm_wrapper_time` ≈ `baseline`: No wrapper overhead
- If `llm_wrapper_time` > `baseline`: Wrapper overhead exists
- If `thread_submit_time` > `llm_wrapper_time`: Thread pool overhead

### Step 4: Apply Additional Fixes (If Needed)

**If LiteLLM routing overhead:**
```python
# In provider.py
llm = LLM(
    model="ollama/qwen2.5:7b",  # Direct provider prefix
    base_url="http://localhost:11434",
)
```

**If thread pool overhead:**
- Use async LLM client (requires CrewAI async support)
- Or increase timeout to 10s per agent

**If model is slow:**
- Use faster model (qwen2.5:3b)
- Or increase timeout to 10s per agent

### Step 5: Re-measure
After applying additional fixes, re-run analysis to verify improvement.

---

## 8. Success Criteria

| Criteria | Target | Measurement |
|----------|--------|-------------|
| Raw Ollama baseline | ~5s | BASELINE_RAW_OLLAMA |
| CrewAI wrapper overhead | <1s | llm_wrapper_time - baseline |
| Total per-agent time | <8s | LAYER_TIMINGS.total_time |
| No TASK_TIMEOUT | Yes | No timeout logs |
| All 3 agents execute | Yes | 3 AGENT_SUCCESS logs |
| Total analysis <10s | Yes | CREW_SUCCESS total_time |

---

## 9. Architecture Preservation

**Verified:**
- ✅ CrewAI preserved (not bypassed)
- ✅ LiteLLM preserved (not bypassed)
- ✅ 3-agent pipeline maintained
- ✅ Agent responsibilities unchanged
- ✅ Deterministic core preserved
- ✅ No architecture redesign

**Changes:**
- Configuration optimization only (verbose=False)
- Instrumentation added (no functional changes)
- Baseline measurement (no functional changes)

---

## 10. Conclusion

### What Was Done
1. Reverted CrewAI bypass (using proper wrapper)
2. Added layer-by-layer instrumentation
3. Added raw Ollama baseline measurement
4. Added CrewAI configuration audit
5. Disabled verbose mode (configuration optimization)

### What Was NOT Done
- ❌ Did not bypass CrewAI
- ❌ Did not bypass LiteLLM
- ❌ Did not change architecture
- ❌ Did not increase timeout (yet)

### Expected Outcome
- If verbose mode was the bottleneck: All agents execute successfully
- If LiteLLM routing is the bottleneck: Additional optimization needed
- If thread pool is the bottleneck: Additional optimization needed
- If model is slow: Timeout increase or faster model needed

### Next Action
Run analysis request to collect logs and identify the actual bottleneck based on measurements.

---

**Instrumentation complete. Configuration optimized. Ready for verification.**

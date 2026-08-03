# CrewAI + LiteLLM Latency Layer Analysis

**Date:** 2026-08-03  
**Objective:** Measure each layer independently to identify where 3-4 seconds of latency is introduced

---

## Measurement Approach

### Layers Being Measured

1. **Raw Ollama HTTP API** - Baseline measurement via direct httpx call
2. **Prompt Construction** - Time to build prompt strings
3. **Thread Pool Submission** - asyncio.to_thread overhead
4. **CrewAI LLM Wrapper** - CrewAI's llm.call() method
5. **LiteLLM Routing** - Provider detection and routing (inside CrewAI wrapper)
6. **Agent Configuration** - Memory, verbose, delegation settings
7. **Task Execution** - CrewAI task execution overhead
8. **Output Parsing** - Response parsing and validation

---

## Instrumentation Added

### 1. Raw Ollama HTTP API Baseline

```python
async def _measure_raw_ollama_http(self, prompt: str, timeout: float = 8.0) -> tuple[Optional[str], float]:
    """Measure raw Ollama HTTP API timing (baseline)."""
    # Direct httpx call to Ollama /api/generate endpoint
    # No CrewAI, no LiteLLM, no wrapper overhead
```

**Log Output:**
```
RAW_OLLAMA_HTTP base_url=http://localhost:11434 model=qwen2.5:7b
RAW_OLLAMA_HTTP_RESULT time=5.234s chars=87
BASELINE_RAW_OLLAMA time=5.234s
```

### 2. Layer-by-Layer Timing

```python
async def _execute_llm_call(self, llm: Any, backstory: str, prompt: str, timeout: float = 8.0, agent_name: str = "unknown"):
    """Execute a single LLM call with timeout and detailed layer-by-layer instrumentation."""
    t_construct = time.perf_counter()  # Start prompt construction
    
    # Measure prompt size
    backstory_chars = len(backstory)
    prompt_chars = len(prompt)
    total_chars = backstory_chars + prompt_chars
    estimated_tokens = total_chars // 4
    
    construct_time = time.perf_counter() - t_construct
    
    # Layer 1: Thread pool submission
    t_thread_start = time.perf_counter()
    
    # Layer 2: CrewAI LLM wrapper + LiteLLM + actual HTTP call
    t_llm_start = time.perf_counter()
    
    def _call():
        return llm.call([...])  # CrewAI wrapper
    
    # Layer 3: asyncio.wait_for timeout enforcement
    result = await asyncio.wait_for(asyncio.to_thread(_call), timeout=timeout)
    
    thread_time = time.perf_counter() - t_thread_start
    llm_time = time.perf_counter() - t_llm_start
```

**Log Output:**
```
PROMPT_METRICS agent=agronomist backstory_chars=31 prompt_chars=50 total_chars=81 estimated_tokens=20
PROMPT_CONTENT agent=agronomist backstory='Explain weather impact. 1 sentence.' prompt='tomato late_blight. Weather: 25°C, 75% humidity, rain. Impact?'
LAYER_TIMINGS agent=agronomist construct_time=0.001s thread_submit_time=8.523s llm_wrapper_time=8.522s total_time=8.524s
LLM_METRICS agent=agronomist result_chars=87 result_tokens=21
```

### 3. CrewAI Configuration Audit

```python
def _audit_crewai_config(self):
    """Audit CrewAI configuration to identify latency sources."""
    # Check LLM type, memory, verbose, temperature
    # Check agent verbose, allow_delegation
```

**Log Output:**
```
CREWAI_CONFIG_AUDIT starting
CREWAI_LLM_CONFIG type=LLM
CREWAI_MEMORY enabled=False
CREWAI_VERBOSE enabled=True
CREWAI_TEMPERATURE value=0.7
CREWAI_AGENT agronomist verbose=True allow_delegation=False
CREWAI_CONFIG_AUDIT completed
```

---

## Expected Log Analysis

### Scenario 1: Latency in Thread Pool Submission

**If thread_submit_time >> baseline_raw_ollama:**
```
BASELINE_RAW_OLLAMA time=5.0s
LAYER_TIMINGS agent=agronomist construct_time=0.001s thread_submit_time=8.5s llm_wrapper_time=8.5s
```

**Diagnosis:** Thread pool submission (asyncio.to_thread) adds overhead
**Solution:** Use async LLM client instead of thread pool

### Scenario 2: Latency in CrewAI LLM Wrapper

**If llm_wrapper_time >> baseline_raw_ollama:**
```
BASELINE_RAW_OLLAMA time=5.0s
LAYER_TIMINGS agent=agronomist construct_time=0.001s thread_submit_time=8.5s llm_wrapper_time=8.5s
```

**Diagnosis:** CrewAI LLM wrapper adds overhead
**Next Step:** Need to measure LiteLLM separately (requires deeper instrumentation)

### Scenario 3: Latency in LiteLLM Routing

**If llm_wrapper_time >> baseline_raw_ollama and thread_submit_time ≈ llm_wrapper_time:**
```
BASELINE_RAW_OLLAMA time=5.0s
LAYER_TIMINGS agent=agronomist construct_time=0.001s thread_submit_time=8.5s llm_wrapper_time=8.5s
```

**Diagnosis:** LiteLLM routing adds overhead
**Solution:** Use direct provider configuration (skip LiteLLM routing)

### Scenario 4: No Latency in Wrapper

**If llm_wrapper_time ≈ baseline_raw_ollama:**
```
BASELINE_RAW_OLLAMA time=5.0s
LAYER_TIMINGS agent=agronomist construct_time=0.001s thread_submit_time=5.1s llm_wrapper_time=5.1s
```

**Diagnosis:** No wrapper overhead, latency is in actual Ollama call
**Solution:** Use faster Ollama model or increase timeout

---

## Configuration Optimization Options

### Option 1: Disable Verbose Mode

**If verbose=True is causing overhead:**
```python
# In agriforge_agents.py
return Agent(
    role="Agronomist",
    goal="Explain weather impact on disease spread.",
    backstory="...",
    verbose=False,  # Disable verbose mode
    allow_delegation=False,
    llm=self.llm,
    tools=tools,
)
```

### Option 2: Disable Memory

**If memory is enabled and causing overhead:**
```python
# In provider.py
llm = LLM(
    model=model_name,
    api_key=api_key,
    base_url=base_url,
    memory=False,  # Disable memory
)
```

### Option 3: Lower Temperature

**If high temperature causes slower generation:**
```python
llm = LLM(
    model=model_name,
    temperature=0.3,  # Lower temperature for faster generation
)
```

### Option 4: Use Async LLM Client

**If asyncio.to_thread is causing overhead:**
```python
# Use async LLM client instead of thread pool
# Requires CrewAI async support
```

### Option 5: Skip LiteLLM Routing

**If LiteLLM routing is causing overhead:**
```python
# Use direct provider configuration
llm = LLM(
    model="ollama/qwen2.5:7b",  # Direct provider prefix
    base_url="http://localhost:11434",
)
```

---

## Next Steps

### 1. Run Analysis

Execute a full analysis request and collect logs:
```
CREWAI_CONFIG_AUDIT
BASELINE_RAW_OLLAMA
PROMPT_METRICS
LAYER_TIMINGS
```

### 2. Compare Timings

Compare:
- `BASELINE_RAW_OLLAMA` vs `LAYER_TIMINGS.llm_wrapper_time`
- `construct_time` (should be <0.01s)
- `thread_submit_time` vs `llm_wrapper_time`

### 3. Identify Bottleneck

Based on comparison:
- If `llm_wrapper_time` ≈ `baseline`: No wrapper overhead
- If `llm_wrapper_time` > `baseline`: Wrapper overhead exists
- If `thread_submit_time` > `llm_wrapper_time`: Thread pool overhead

### 4. Apply Configuration Fix

Based on bottleneck:
- Verbose mode → Set verbose=False
- Memory → Set memory=False
- Temperature → Lower to 0.3
- LiteLLM routing → Use direct provider prefix
- Thread pool → Use async client

### 5. Re-measure

After applying fix, re-run analysis to verify improvement.

---

## Success Criteria

| Criteria | Target | Measurement |
|----------|--------|-------------|
| Raw Ollama baseline | ~5s | BASELINE_RAW_OLLAMA |
| CrewAI wrapper overhead | <0.5s | llm_wrapper_time - baseline |
| Total per-agent time | <8s | LAYER_TIMINGS.total_time |
| No TASK_TIMEOUT | Yes | No timeout logs |
| All 3 agents execute | Yes | 3 AGENT_SUCCESS logs |

---

## Expected Outcomes

### Best Case: Configuration Fix Solves It

If verbose mode or memory is causing overhead:
- Fix: Set verbose=False, memory=False
- Result: llm_wrapper_time ≈ baseline_raw_ollama
- Total: ~5s per agent, all 3 agents execute successfully

### Medium Case: LiteLLM Routing Overhead

If LiteLLM routing adds ~1-2s:
- Fix: Use direct provider prefix (ollama/qwen2.5:7b)
- Result: llm_wrapper_time ≈ baseline_raw_ollama + 0.5s
- Total: ~5.5s per agent, all 3 agents execute successfully

### Worst Case: Thread Pool Overhead

If asyncio.to_thread adds ~2-3s:
- Fix: Use async LLM client (requires CrewAI async support)
- Result: llm_wrapper_time ≈ baseline_raw_ollama
- Total: ~5s per agent, all 3 agents execute successfully

### If All Else Fails: Increase Timeout

Only if:
- All configuration optimizations applied
- Wrapper overhead is minimal (<0.5s)
- Ollama baseline is consistently >5s

Then:
- Increase timeout from 8s to 10s per agent
- This is NOT hiding the problem, but accommodating actual model latency

---

**Analysis instrumentation complete. Run analysis to identify bottleneck.**

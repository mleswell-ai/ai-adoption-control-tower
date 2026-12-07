# The agent runtime (T33) - how the loop works

**What this is.** The small piece of Python that turns the Control Tower's version 2 roles into real agents. It calls a model through the API, gives it read-only tools, loops, and leaves a trace of every step. It uses standard-library Python only (`urllib`, `json`, `concurrent.futures`), with no agent framework and no third-party package. All data is synthetic (Fictional Services).

**What is proven and what is not.** The tests prove the loop, the limits, the allowed-list refusal, retries, parallel runs, replay and key handling, using a scripted model and a fake network. The live proof is one command on the laptop with a real key (`python tower.py run demo`), recorded in the T33 notes with its measured tokens. Replay proves that the code and tools give the same result from the same model answers. It says nothing about how much the model varies between live runs, which T14 measures.

---

## 1. The loop in one picture

```
 task ──► [1] send: system prompt + conversation + definitions of ALLOWED tools only
              │
              ▼
          model answer ──► written to the trace (tokens, seconds, stop reason)
              │
      ┌───────┴──────────────────────────────┬───────────────────────────┐
  asks for tools                          final answer                 anything else
      │                                      │                     (refusal, cut off)
 [2] registry: on the allowed list?        complete                failed / incomplete
      no  ─► refused, logged, sent back as an error
      yes ─► check arguments ─► run the read-only function
      │
 [3] results sent back inside <tool_data> tags, marked as data
      │
 [4] limits checked in code: steps, seconds, tokens ──► stop cleanly if reached
      │
      └──► back to [1]. The LAST allowed step sends the same tools with tool use
           switched off ("none") and asks for the answer.
```

In plain English, line by line:

1. **Send.** The runtime sends the agent's instructions, the conversation so far and the definitions of the tools on that agent's allowed list. Nothing else is offered.
2. **Check the request for tools.** If the model asks for a tool, the registry checks it is on the allowed list. If not, the call is refused, written to the trace as `tool_refused` and returned to the model as an error, and the function never runs. If it is allowed, its arguments are checked against the declared types and allowed values first.
3. **Return results as data.** Results go back inside `<tool_data>` tags, and the system prompt says that anything inside them is data, not instructions. This lowers the risk, but does not remove it (NCSC, 2025). That is why every tool is read-only and why code, not the model, decides anything consequential.
4. **Check the limits.** After every model call the runtime adds up tokens and time, and stops the run if a limit is passed. The last allowed step is kept for the answer.

Every run ends with one status from a single list: `complete`, `insufficient_data`, `incomplete`, `timed_out`, `budget_stopped`, `failed` or `blocked`. The runtime sets all of them except `insufficient_data` and `blocked`, which come from the report checks built in T34.

## 2. The files

| File | Job |
|---|---|
| `core/model_client.py` | One interface with two implementations. `LiveClient` calls the API with `urllib` and reads the key from an environment variable at the moment of each call. `ReplayClient` returns saved answers and uses no key and no network. Also holds the outbound check, which refuses to send a staff ID or a listed name. |
| `core/registry.py` | Tools: name, one-line description, typed arguments, read-only flag. It refuses to register a tool not declared read-only, and it refuses any call that is off the allowed list. The flag is a declaration: that each wrapped function really only reads was checked by reading its code, and every new tool needs the same check. |
| `core/runtime.py` | The loop, the limits and `run_many()` for parallel runs. |
| `core/trace.py` | Trace writing, redaction, the key search, the Decision Log reference and purge. |
| `core/runtime_cli.py` | The `tower.py` commands below. |
| `tools/demo.py` | The first two tools, wrapping tested version 1 functions: `adoption_summary` (core/adoption.py) and `pending_approvals` (core/approvals.py, roles only, with no approver names). |
| `agents/demo/instructions.md` | The demo agent's instructions. `agents/demo/ping.md` holds the one-word connection check. |
| `data/config_v2.json` | The model ID, client settings, each agent's prompt file, allowed tools and limits, parallel settings, trace retention and price (empty until you confirm one). Change only through A8. |
| `tests/test_runtime.py` | 72 tests. |
| `tests/mutation_check_runtime.py` | Breaks 19 safeguards one at a time and checks a test fails each time. |

## 3. Commands

```
python tower.py run ping                 one small live call: proves the key works
python tower.py run demo                 the two-tool demo agent, live; prints the answer and RUN-id
python tower.py run demo "QUESTION"      the same, with your own question
python tower.py replay RUN-...           re-run from the saved answers: no key, no network; prints EQUAL or what differs
python tower.py trace show RUN-...       every model call and tool call as a table
python tower.py trace list               all runs
python tower.py cost RUN-...             tokens, seconds and model calls; money only from a price you have confirmed
python tower.py trace purge [--confirm]  traces older than the retention period (lists only, unless --confirm)
python -m unittest tests.test_runtime -v the runtime tests
python tests/mutation_check_runtime.py   the deliberate-fault check
```

## 4. Setting the key on Windows (once)

The key lives only in an environment variable on your laptop. Never put it in a file, in Drive, on GitHub or in a chat.

1. Create a key in the Claude Console (console.anthropic.com, API keys). Copy it.
2. Press the Windows key and type **environment**. Choose **Edit environment variables for your account**.
3. Under **User variables**, choose **New**. Variable name: `ANTHROPIC_API_KEY`. Variable value: paste the key. Choose **OK**, then **OK** again.
4. Close every PowerShell window and open a new one, so it picks up the variable.
5. Check that the variable is set, without printing the key:
   ```
   python -c "import os; print('key set' if os.environ.get('ANTHROPIC_API_KEY') else 'key missing')"
   ```
6. Run the connection check, then the demo:
   ```
   cd "$HOME\Documents\AI Control Tower"
   python tower.py run ping
   python tower.py run demo
   ```

The Claude app's Linux shell cannot see Windows environment variables, so the live commands are run by you in PowerShell. Everything else, including replay and the tests, runs without the key.

**To remove the key later:** repeat steps 2 and 3, select the variable and choose **Delete**. Then revoke the key in the Console.

## 5. Limits (set per agent in `data/config_v2.json`)

| Limit | Demo agent | What happens at the limit |
|---|---|---|
| Steps (model calls) | 5 | The last step sends the same tools with `tool_choice: none` and asks for the answer. If the model still asks for a tool, the run ends `incomplete`, and no tool runs on that step. |
| Seconds | 240 | Checked before each call, after each call, and after the tools have run. Each HTTP call also carries a time-out of the smaller of 120 seconds and the time left, but `urllib` applies it to each wait for data, not to the whole call, so a very slow, trickling answer can run past the limit before the next check catches it. The run ends `timed_out`. |
| Tokens | 60,000 | Counted after each call as every input token (uncached, cache-written and cache-read) plus every output token, which includes thinking. Once the total is over the limit, the run ends `budget_stopped` and no further tools run. |
| Output tokens per call | 4,000 | Sent as `max_tokens`. A cut-off answer ends `incomplete`. |
| Runs at once | 3, launched 2 seconds apart | Further runs wait. These are `run_many()`'s defaults and the values in `config_v2.json` (`parallel`). No T33 command launches parallel runs, so the config values are first read in T37, when the Chief of Staff starts calling `run_many()`. |

**The limits are strict.** If the call that passes a time or token limit brings back an answer, the answer is kept in `final.txt` for reading, but the status is still `timed_out` or `budget_stopped`, so it is never treated as a finding.

All of these values are judgement calls (design spec D40). They are measured in T33 and T34 and frozen before T14.

## 6. When a call fails

The client handles each failure by its class, inside the run that hit it, with at most 3 retries, within that run's time limit:

| What came back | What the client does |
|---|---|
| 429 spend cap (error code `enforced_spend_limit_reached`) | Does not retry, because it does not clear by retrying. The run ends `failed`, and `run_many()` starts no further runs, including any already queued. |
| Other 429 (a rate or ramp limit) | Waits for `retry-after` (in seconds or as a date), or backs off if there is none, then retries. If the wait would pass the time limit, the run ends `timed_out`. |
| 529 overloaded, 500 and other 5xx, 504, 408, 409 | Retries after 1, 2 then 4 seconds. |
| A time-out on one call | Retries once. |
| 400, 401, 402, 403, 404, 413 | Does not retry, unless the API sends `x-should-retry: true`, when it retries within the same limit of 3. The run ends `failed`, with the API's message. |
| `x-should-retry: false` | Does not retry, whatever the status. |
| Anything else that breaks the call (for example a connection dropped mid-answer) | Treated as a connection error and retried with back-off. Only the error's type name is kept, never its text, which could contain request data. |
| A key with a space or line break inside it | Refused before any call, with a message that does not show the key. |

**Parallel runs.** Each run has its own conversation, its own trace folder and its own retries. A rate limit in one run is handled inside that run, and the others carry on (tested). A crash in one run becomes a `failed` result and does not stop the rest (tested). If anything unexpected goes wrong inside a run, it still ends with a `failed` status, a closing trace event and a `summary.json` (tested).

**Stop reasons from the API**, all handled: `end_turn` and `stop_sequence` give the answer; `tool_use` runs the tools; `max_tokens` and `model_context_window_exceeded` end `incomplete`; `refusal` ends `failed`; `pause_turn` is not expected, because no server tools are used, so it also ends `failed`.

## 7. The trace

One folder per run: `runs/RUN-xxxxxxxxxxxx/`

| File | Holds |
|---|---|
| `run.json` | The task, agent, model, tools, limits, config version and instructions fingerprint |
| `trace.jsonl` | One line per event: `model_call`, `tool_call`, `tool_refused`, `retry`, `error`, `limit`, `final` |
| `responses/` | Each model answer in full, with its request fingerprint, used by replay |
| `results/` | Each tool result in full |
| `summary.json` | Status, steps, tool calls, tokens, seconds, model, and the reference `run:RUN-... trace:...` |
| `final.txt` | The answer. A replay stamps it REPLAY. |

**What is never written:** request headers (so the key never is), environment variables, staff IDs, or the names listed in `config.json`. Text is redacted before it is written, and `tests/test_runtime.py` searches every run file for the key and for key-like patterns. On the laptop, with the key set, it also searches the project folder for the real key. It never enters a folder named `sealed`, so a key saved there would not be found.

**Decision Log link.** A version 2 Decision Log row puts `run:RUN-... trace:<fingerprint>` in its existing evidence column: references only, with no staff data (design spec 7.2). T33 writes no Decision Log rows, because a demo run is not a recommendation.

**Retention.** `trace_retention_days` is 90 (a judgement call, design spec D33). `trace purge` lists the runs older than that; with `--confirm` it deletes their trace, responses, results, run file and answer, and keeps only `summary.json`, which holds counts and references. A purged run cannot be replayed, and the command says so. Traces behind T14 and T38 are synthetic and are kept as portfolio evidence.

**Mapping to OpenTelemetry** (the generative AI conventions, status Development, so not stable):

| This trace | OpenTelemetry attribute | Checked at source |
|---|---|---|
| `model` (requested) / response model | `gen_ai.request.model` / `gen_ai.response.model` | Yes |
| `tokens_in` / `tokens_out` | `gen_ai.usage.input_tokens` / `gen_ai.usage.output_tokens` | Yes |
| `stop_reason` | `gen_ai.response.finish_reasons` | Yes |
| `run_id` | `gen_ai.conversation.id` | Yes |
| `error_type` | `error.type` (stable) | Yes |
| `arguments` / full result in `results/` | `gen_ai.tool.call.arguments` / `gen_ai.tool.call.result` (off by default) | Yes |
| `tool`, `tool_call_id`, `agent` | Tool-name, call-ID and agent attributes | Not confirmed: the sections that define them were not reached |

## 8. Replay

`python tower.py replay RUN-...` runs the same agent again, using `ReplayClient` and the saved answers in `responses/`. Each answer is keyed by agent and step. It is returned only if the new request has exactly the same fingerprint as the one recorded, so any change to the code, instructions, tools or data stops the replay with `replay_drift` and is not hidden (tested). The tools really run, against the current data, and their result fingerprints are compared. Each tool call's argument fingerprint is stored in the trace, so the comparison does not depend on redacted text. The command prints `EQUAL` only if the status, answer, steps, tool calls with their results, and token counts all match.

## 9. Design choices and the evidence behind them

| Choice | Source (read at source on 4 December 2026 unless stated) | Strength |
|---|---|---|
| Request and response fields, tool blocks, stop reasons, errors, retry headers, API version 2026-10-21 with no sampling settings, forced tool choice rejected on newer models, thinking blocks passed back unchanged | Anthropic, Claude API documentation: [Create a Message](https://platform.claude.com/docs/en/api/messages/create); [Handle tool calls](https://platform.claude.com/docs/en/agents-and-tools/tool-use/handle-tool-calls); [Define tools](https://platform.claude.com/docs/en/agents-and-tools/tool-use/define-tools); [Stop reasons](https://platform.claude.com/docs/en/build-with-claude/handling-stop-reasons); [Errors](https://platform.claude.com/docs/en/api/errors); [Rate limits](https://platform.claude.com/docs/en/api/rate-limits); [Versioning](https://platform.claude.com/docs/en/api/versioning); [Migration to 2026-10-21](https://platform.claude.com/docs/en/api/migration-2026-10-21); [Thinking](https://platform.claude.com/docs/en/build-with-claude/thinking); [Pricing](https://platform.claude.com/docs/en/about-claude/pricing) | Vendor documentation, used only for how the product works. These facts change, so re-read the pages before relying on them. |
| Direct API calls and a loop of our own, not a framework | Schluntz and Zhang, Anthropic (19 December 2024), [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents): start with the API directly; frameworks can hide prompts and responses. | Weak (vendor opinion). **Judgement call.** The real reasons are being able to explain every line, no third-party dependency, and a platform-neutral transfer. The cost is that retries, concurrency and tracing are written and tested by hand. |
| Step, time and token limits, enforced in code | OWASP (2025), [LLM10:2025 Unbounded Consumption](https://genai.owasp.org/llmrisk/llm102025-unbounded-consumption/): quotas, time-outs and throttling. Schluntz and Zhang (2024): a maximum number of iterations as a stopping condition. Lin et al. (2026), [BAGEN: Are LLM Agents Budget-Aware?](https://arxiv.org/abs/2606.00198) (preprint, abstract): frontier agents keep spending on tasks they will fail, and stopping early saved 28% to 64% of tokens on failed runs, which supports a limit in code over trusting the model to stop. | Moderate for having limits (practitioner guidance and a preprint). Every value is a **judgement call**. |
| Reserve the last step: same tools, `tool_choice: none`, ask for the answer | Yang et al. (Baidu, 14 September 2026), [Online Video Agent Harness](https://arxiv.org/pdf/2609.12818) (preprint, the method and Table 4 read): the same mechanism gave 0% non-termination at every step limit tested (n = 217, single runs), with overlapping accuracy intervals across limits. Claude documentation: `none` is accepted where forced choice is not. | Weak (one preprint, a different task). |
| Read-only tools, allowed lists, refusal of anything else | OWASP (2025), [LLM06:2025 Excessive Agency](https://genai.owasp.org/llmrisk/llm062025-excessive-agency/): minimise tools, their functions and their permissions; enforce authorisation outside the model. DSIT (31 January 2025), [Code of Practice for the Cyber Security of AI](https://www.gov.uk/government/publications/ai-cyber-security-code-of-practice/code-of-practice-for-the-cyber-security-of-ai), 2.6: permissions only as needed for function. NCSC (20 August 2026), [Managing the cyber risk of agentic AI](https://www.ncsc.gov.uk/blogs/managing-the-cyber-risk-of-agentic-AI): only the permissions the task needs. | Strong (UK government guidance and practitioner consensus) |
| Tool results are data, clearly delimited; nothing consequential depends on them | NCSC (8 December 2025), [Prompt injection is not SQL injection (it may be worse)](https://www.ncsc.gov.uk/blog-post/prompt-injection-is-not-sql-injection): models do not separate instructions from data, so rely on deterministic safeguards and limit privileges. | Strong for the principle. The tags lower the risk and do not remove it. |
| A trace of every model and tool call | DSIT (2025), provisions 12.1 (log system and user actions) and 8.3 (audit log of prompt and configuration changes: hence the instructions fingerprint in `run.json`). NCSC (2026): collect agent transcripts and protect the logs. UK AI Security Institute, [Inspect eval logs](https://inspect.aisi.org.uk/eval-logs.html): transcripts and token usage recorded as standard. | Moderate to strong for tracing. The field names are the project's own (**judgement call**). |
| Replay from saved answers | Inspect (above) as a working precedent for logged model calls. | **Judgement call.** It proves the code path, not the model's behaviour. |
| Retry by error class, with a bound, following `retry-after` and `x-should-retry` | Claude documentation (Errors; Rate limits): a spend-cap 429 carries no `retry-after` and does not clear by retrying; a sudden burst can be refused, hence the 2-second stagger. | Vendor documentation. The retry count, delays and stagger are **judgement calls**. No study of rate-limit handling in parallel agent runs was found. |
| Traces redacted, time-limited and purgeable; Decision Log rows carry references only | ICO, [Right to erasure](https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/individual-rights/individual-rights/right-to-erasure/) (read in full; page marked under review after the Data (Use and Access) Act 2025): the right is not absolute, applies on listed grounds with exemptions, and covers backups ("beyond use"); the page does not address system or audit logs. ICO storage limitation guidance (design spec D33): the controller must justify each retention period. | Strong for the duties. The 90-day period is a **judgement call**. That logs fall under these duties is an inference, because the ICO page is silent on logs. |
| No sampling settings sent | Claude documentation (Versioning; Migration): `temperature`, `top_p` and `top_k` return a 400 error under 2026-10-21, and nothing replaces them. | Vendor documentation. So run-to-run variation is measured by repeats in T14. |

**Evidence that cuts against this design.** Hand-written loops have no community testing behind them. That is why the deliberate-fault check exists, and why this runtime does only the minimum. The limits will sometimes stop correct work early. The two preprints on limits are on benchmark tasks, not business analysis, and neither is UK-based.

## 10. Known limits (stated, not hidden)

- **One provider.** Only one live client exists. Another provider could be swapped in behind the same interface, but this is designed for, not tested.
- **The outbound check matches patterns.** It blocks the staff-ID format and the listed names. It cannot catch every way free text might describe a person. T34's labelling step adds its own controls.
- **Saved model answers are not redacted,** because replay must send thinking blocks back exactly as received. The model sees aggregates only, and the outbound check keeps staff IDs and listed names out of every request.
- **Waiting threads.** A thread waiting on the network cannot be stopped from outside, so each HTTP call carries its own time-out.
- **Cost.** `cost` treats every input token at the base rate, which overstates cache reads. It shows no money until you confirm a price in `data/config_v2.json`.

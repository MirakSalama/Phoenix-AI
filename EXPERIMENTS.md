# XDNA First Gen Is Alive

[Experiments 242–243](https://miraksalama.github.io/silicon-lab/results.html#delivery) · In four matched rounds, a staged worker delivered Qwen text to the Phoenix AI client callback 22.4% sooner than RC12. Full replies finished 6.1% sooner. Qwen scored 5/8 on both builds. This headless test does not verify window rendering or change installed apps.

[Experiments 238–241](https://miraksalama.github.io/silicon-lab/results.html#comparisons) measured faster INT4 streaming, 16-worker attention and two LFM3 projections. Offline dictation under RTX load fell from 1.467 to 0.721 seconds across four synthetic voices. Full-model throughput remains unverified. These tests change no runtime defaults.

[Silicon Lab 227–243](https://miraksalama.github.io/silicon-lab/results.html) · [Windows XRT starter](https://github.com/MirakSalama/xdna-first-gen-is-alive/blob/main/results/234/RESULTS.md) · [Development QA](https://github.com/MirakSalama/xdna-first-gen-is-alive/blob/main/results/rc12.md) · [Credits and licenses](https://github.com/MirakSalama/xdna-first-gen-is-alive/blob/main/results/SOURCES.md)

**[Research archive through 243](https://github.com/MirakSalama/xdna-first-gen-is-alive#227)** · [Ternary Bonsai 219–226](https://github.com/MirakSalama/xdna-first-gen-is-alive#219) · [Three-client benchmarks](https://github.com/MirakSalama/phoenix-core/blob/main/Phoenix%20Core/qa/bonsai226/RESULTS.md) · [Silicon Lab replay](https://miraksalama.github.io/silicon-lab/#226)

The guide below preserves the first 167 experiments.

**What can a first-generation AMD Ryzen AI NPU actually do?** A field guide to 167 numbered experiments on one Ryzen 5 8645HS laptop. Start with the measurements below, then jump to the experiment that tested your question.

[Research home](https://github.com/MirakSalama/xdna-first-gen-is-alive) · [Phoenix AI](https://github.com/MirakSalama/Phoenix-AI) · [Phoenix XDNA 1 Runtime](https://github.com/MirakSalama/phoenix-xdna1-runtime)

## Record book

| Question | Best relevant evidence | Where to look |
| --- | --- | --- |
| How high did integer math go? | **17.81 TOPS** fastest launch, **17.65 TOPS** timed average, Performance mode | [167](#167) |
| What about floating point? | **7.57 BF16 TFLOPS** fastest launch in Turbo. Performance held **7.17** on average | [167](#167) |
| What lasted 20 seconds continuously? | **17.51 TOPS** timed in Turbo, **17.33** including host checks | [144](#144) |
| How fast did data reach the NPU? | **39.09 GB/s** median useful reads with four active columns in Turbo, 38.54 with five | [142](#142) |
| How fast did LFM3 read prompts? | **56.64 prompt tokens/s** on a selected workload, 54.91 on the first 256 positions of conversation tests | [157](#157) · [158](#158) |
| How fast did LFM3 write usable answers? | **16.02 generated tokens/s** across six turns in the original 8-bit run. The faster 19.38 run failed quality checks | [163](#163) · [166](#166) |
| Did four chats benefit? | **124.31 tokens/s combined** on LFM2.5 230M over short synchronized chats | [098](#098) |
| Did combining everything help? | Ordinary chats took **81.37 → 95.89 s**. A separate interrupted session took **32.11 → 24.26 s** before loading | [167](#167) |

**Why the records differ.** One launch, a timed average and a wall-clock average answer different questions. The two math benchmarks use different instructions and cannot be added. A fast prompt reader can still be a slow writer. Four independent chats share work, so their combined speed is not the speed a single person sees.

## Find your question

- [Where did the engines come from?](#origins) · 001–025
- [How did Bionic, GPUs and packed weights fit in?](#runtime) · 026–049
- [Why was Bonsai hard?](#bonsai) · 050–078
- [Which optimizations survived validation?](#workers) · 079–104
- [What made follow-ups faster?](#history) · 105–135
- [Can we reach all twenty tiles?](#silicon) · 136–149
- [What improved real conversations?](#answers) · 150–167
- [Methods, sources and contributing](#methods)

### Reading the evidence

**Numbering.** Whole numbers follow the original archive. Decimal suffixes identify separately documented replays, corrected builds or related branches, including controls reused in later comparisons. Multiple timed samples, power settings in one sweep and internal retries stay together. Decimal labels are editorial and do not rename the source folders.

The test machine used Windows, a Ryzen 5 8645HS with a first-generation XDNA NPU, Radeon 760M integrated graphics and an RTX 4050 Laptop GPU. The experiments include CPU and GPU controls, app work and hybrid trials. Only explicitly identified NPU runs establish NPU performance. An NPU-only model run still uses the host to set up weights, submit work and handle text.

This is a curated results index, not a source distribution. It covers every numbered slot through 167 plus related branches. Two slots lack a standalone record. Entries describing a test without a result do not imply a pass. Search for a three-digit number or a model name. Unless noted, comparisons are within the named test. Different prompts, drivers, power modes and output lengths can change rankings.

## Origins

*001–025 · From device checks to local chat, speech and tools*

<a id="001"></a>
**001 · First contact** — The bundled Ryzen AI quick test passed. That established basic driver and device access.

<a id="002"></a>
**002 · Webcam detection** — YOLOv8 ran on matching frames. Median NPU inference was about 7.5 times faster than the CPU in this setup.

<a id="003"></a>
**003 · Five vision models** — Four favored the NPU. The exception made operator placement worth checking.

<a id="004"></a>
**004 · Where the math ran** — Changing one provider setting moved a ResNet50 test from CPU-only execution to 393 NPU-assigned nodes. A provider name alone is weak evidence.

<a id="005"></a>
**005 · Direct kernels** — Small custom operations ran through IRON and XRT. Launch costs dominated a tiny vector task.

<a id="006"></a>
**006 · First full LFM2.5 230M path** — Model calculations ran on the NPU at roughly 450 ms per token. This is the historical comparison for 010.

<a id="007"></a>
**007 · Interactive chat** — The early design supported short conversations. Fixed context was the practical starting point.

<a id="008"></a>
**008 · Long context** — Chunking attention extended the reachable history, with a large latency cost.

<a id="009"></a>
**009 · Prompt batching** — Reusing projections helped. The batched CPU control still led on the tested prompt.

<a id="010"></a>
**010 · Eight-tile engine** — Short-context generation dropped to 17.2 ms per token, about 58 tokens/s. Batching four prompt positions reached 4.6 ms per position.

<a id="011"></a>
**011 · Parakeet speech recognition** — The initial provider route could not handle the full workflow. A hybrid approach established an accuracy reference.

<a id="012"></a>
**012 · Parakeet encoder** — The NPU encoder processed ten seconds of audio in about 185 ms. Word error rate matched the full-precision reference at 2.19% over 210 samples. This measures the encoder.

<a id="013"></a>
**013 · Shared sessions** — Compared independent requests and warm aggregate throughput across slot counts. Separate throughput from the wait per request.

<a id="014"></a>
**014 · Collaborative workers** — Compared serial and parallel requests across devices. Independent tasks can overlap while dependent work still waits.

<a id="015"></a>
**015 · Tiny specialist swarm** — Small local models supplied specialist notes. Some replies paired a correct numerical result with the wrong option letter, so scoring needed both.

<a id="016"></a>
**016 · Record gap** — No standalone record located. No result attributed.

<a id="017"></a>
**017 · Record gap** — No standalone record located. No result attributed.

<a id="018"></a>
**018 · Tool authoring** — Tested whether a local model could write a small tool and then invoke it successfully.

<a id="019"></a>
**019 · Power modes** — Compared generation under different driver settings. See 059 for sustained model work and 144 for raw arithmetic.

<a id="020"></a>
**020 · Startup cost** — Compared source and packaged NPU launch paths. Loading and answer speed need separate timers.

<a id="021"></a>
**021 · Gemma and Qwen** — Recorded local model runs and discrete GPU repeats to check the stability of comparisons.

<a id="022"></a>
**022 · Workbook verification** — Checked multi-step investment arithmetic against recalculated values, including an increase in upfront cost.

<a id="023"></a>
**023 · NPU optimization screen** — Compared local variants one at a time, including prompt processing and quantization. This was a screening harness.

<a id="024"></a>
**024 · Dictation chunks** — Compared 10- and 20-second chunks on identical audio using the CPU fallback.

<a id="025"></a>
**025 · GPU prompt, NPU answer** — In a 368-token LFM2.5 350M test, Radeon assistance cut prompt time from 4,597 to 453 ms. The RTX run went from 4,520 to 376 ms. Both were hybrid.


## Runtime

*026–049 · Bionic, model formats and practical controls*

<a id="026"></a>
**026 · TensorRT comparison** — Established an NVIDIA reference alongside other local engines. GPU numbers are separate from XDNA results.

<a id="027"></a>
**027 · First Bionic backend** — Established the first Phoenix runtime pack for GGUF model work. Use 122 for a later direct comparison.

<a id="028"></a>
**028 · Repeated weight use** — Cached work on retained rows and checked for intervening writes. Stale rows would invalidate results.

<a id="029"></a>
**029 · Compact cache** — Changed which projections could remain available on the LFM3 Q4 path.

<a id="030"></a>
**030 · Prompt offload** — Measured prompt processing separately from generation, including a 512-token Gemma trial.

<a id="031"></a>
**031 · Startup tuning** — A six-thread LFM3 candidate cut open-to-first-text time by 9.6% on the specified workload.

<a id="032"></a>
**032 · Bonsai baseline** — Compared releases and CPU controls on a large one-bit model. Partial offload does not establish full-model NPU execution.

<a id="033"></a>
**033 · Hybrid placement** — Short counting prompts sent no work to the NPU under one prompt-only strategy. Check actual dispatch.

<a id="034"></a>
**034 · Packed one-bit head** — A prepared weight slice shrank by 93%. This was a storage result for part of the model.

<a id="035"></a>
**035 · Runtime stability** — Checked split output scoring in repeated Bionic counting requests.

<a id="036"></a>
**036 · Output split sweep** — Moving the whole output head to the NPU reduced generation from 5.14 to 3.29 tokens/s versus Radeon.

<a id="037"></a>
**037 · First-token switch** — Tested switching back to Radeon after the first prediction. The transfer has to pay for itself.

<a id="038"></a>
**038 · CUDA full offload** — Measured Bonsai on the discrete GPU with different reasoning settings.

<a id="039"></a>
**039 · Vision fit** — Checked whether the vision workload fit the discrete GPU. These background checks did not change saved defaults.

<a id="040"></a>
**040 · Reasoning on CUDA** — Median generation reached 33.33 tokens/s on short tests and 28.72 on longer ones. This is an RTX reference.

<a id="041"></a>
**041 · Persistent defaults** — Recorded and checked the Bonsai load settings so repeated trials could use the same configuration.

<a id="042"></a>
**042 · AirLLM comparison** — A resident 350M baseline reached 47.3 tokens/s. Layer streaming targets memory capacity, a different problem.

<a id="043"></a>
**043 · Memory versus math** — Measured 33.43 GB/s incremental streaming and about 45.7 tokens/s for the fixed-context 350M test.

<a id="044"></a>
**044 · Compact 350M layer** — Eight-bit storage reduced weight reads by 46.8%. Expanding before calculation failed the performance and accuracy gates.

<a id="045"></a>
**045 · Routing and workers** — Checked planner behavior and cancellation for the gatekeeper and heavy workers.

<a id="046"></a>
**046 · Headless terminal** — Established a failing-test workflow for local coding tasks.

<a id="047"></a>
**047 · Four-worker terminal** — Checked routing and the handoff between one writer and reviewers. Worker count alone says little about repair quality.

<a id="048"></a>
**048 · Terminal display** — Captured activity views at different terminal widths to check readability.

<a id="049"></a>
**049 · Hardware baseline** — Recorded model-by-device controls for later trials. Missing combinations should not be treated as zero-speed runs.


## Bonsai

*050–078 · Large-model limits, power modes and memory traffic*

<a id="050"></a>
**050 · Bonsai 27B on XDNA 1** — Established a native NPU path. Getting a large model to execute and making it interactive were separate milestones.

<a id="051"></a>
**051 · Token profile** — Timed the native path and checked a short factual reply. Later comparisons needed fresh controls because the measured rate varied.

<a id="052"></a>
**052 · Combined operations** — Grouped work and compared scores against the control. The scores matched.

<a id="053"></a>
**053 · Reusable buffers** — Reusing allocations improved generation by 9.22% against the same-run control.

<a id="054"></a>
**054 · Larger buffers** — Throughput rose from 0.2766 to 0.2910 tokens/s. Extra memory bought only a small gain.

<a id="055"></a>
**055 · Scale lookup** — The candidate fell to 0.0899 tokens/s versus 0.3016 for 054. Rejected.

<a id="056"></a>
**056 · Skip empty rows** — Packing useful rows gained 3.29% overall. Three of four matched steps improved.

<a id="057"></a>
**057 · Bonsai power modes** — Driver mode changes could report errors even when later readback showed the requested mode. Verify before timing.

<a id="057.1"></a>
**057.1 · Delayed Turbo check** — Rechecked the initially missing mode after the delayed switch. Its small lead did not solve the model bottleneck.

<a id="058"></a>
**058 · Small-model power sweep** — LFM2.5 230M showed much larger mode effects than Bonsai. Windows frequency readings alone were inconclusive.

<a id="058.1"></a>
**058.1 · Performance versus Turbo** — The short rematch allowed five seconds to settle. Average speeds were within 1% and the generated tokens agreed.

<a id="059"></a>
**059 · One-minute runs** — Turbo led Default by about 8.5% and Performance by about 2.4%. All three repeated the same answer error.

<a id="060"></a>
**060 · Prepare weights early** — Moving layout work out of the token loop gained about 1.85% at a cost of roughly 540 MB. The first large allocation stalled before timing.

<a id="061"></a>
**061 · Split the cores** — Assigning six tiles to one job and two to another took 4.16 versus 3.63 ms, about 15% slower.

<a id="062"></a>
**062 · Layer replay** — Grouping 15 matrix calls into four batches cut about 10% from one layer. Roughly 40 ms per layer was still too slow.

<a id="063"></a>
**063 · Hardware activity** — Engine busy time measures how often work is running. The animated tile and GPU diagrams are illustrations, not per-core telemetry.

<a id="064"></a>
**064 · Fifth column** — Separate workers did not receive column zero in this setup. Experiment 136 later demonstrated a different way to reach it.

<a id="065"></a>
**065 · Sixteen-tile attempt** — A final-stage stall prevented treating intermediate timings as full-model throughput.

<a id="066"></a>
**066 · Stall diagnosis** — Corrected host packing while retaining compiled programs. This separated a layout problem from the arithmetic.

<a id="067"></a>
**067 · Shared attention history** — Eight tiles delivered 65.11 tokens/s versus 57.39 on sixteen and 58.53 with shared history.

<a id="068"></a>
**068 · Overlapping work** — Eight tiles reached 66.30 tokens/s. Paired sixteen reached 64.44 and pipelined sixteen reached 63.89.

<a id="069"></a>
**069 · History reads** — Reducing memory reads produced gains ranging from a small regression to about 5%. Context length mattered.

<a id="070"></a>
**070 · Adaptive history** — Kept short prompts on the original path. At 1,025 positions throughput rose from 44.62 to 46.54 tokens/s with matching outputs.

<a id="071"></a>
**071 · Native integration** — Confirmed the adaptive route in a long chat. Seven timed steps were insufficient to establish a lasting speed gain.

<a id="072"></a>
**072 · GGUF as input** — Native and GGUF sources reached 60.68 and 61.05 tokens/s on short prompts after conversion. A smaller file did not shrink the working banks.

<a id="072.1"></a>
**072.1 · Longer answer budget** — Repeated the two truncated questions with 128 tokens. A short answer cap had obscured evaluation.

<a id="073"></a>
**073 · Unpack on the tile** — Short generation dropped from 66.92 to 7.73 tokens/s. Compact transfer alone did not justify the conversion work.

<a id="074"></a>
**074 · Direct compressed arithmetic** — The short comparison reached 13.16 tokens/s versus 7.72 for 073 and 64.48 for the expanded reference.

<a id="075"></a>
**075 · Bonsai direct arithmetic** — The direct path delivered 0.306 versus 0.320 tokens/s for the comparison implementation.

<a id="076"></a>
**076 · Fewer handoffs** — The measured section took 5.10% less time than 062 and 14.86% less than 056.

<a id="077"></a>
**077 · Bonsai matrix isolation** — A fourfold payload reduction saved just 0.10% in this probe. That points away from memory as the dominant cost for this operation.

<a id="078"></a>
**078 · Small-model control** — The same idea saved about 68% on an eight-tile LFM matrix. The bottleneck changed with the operation and model.


## Workers

*079–104 · Weight sharing, GPU controls and independent conversations*

<a id="079"></a>
**079 · Compare model families** — Sharing one read across four inputs raised throughput 2.92 times in an isolated test. See 080 for full-model results.

<a id="079.1"></a>
**079.1 · Automatic profiling** — The original 079b branch cached hardware probes and checked artifact identities. It did not change production routing.

<a id="080"></a>
**080 · Four 230M chats** — The first fast design changed an answer. The corrected version delivered 79.9 versus 65.4 combined tokens/s, with matching IDs.

<a id="081"></a>
**081 · Four LFM3 chats** — Shared execution increased combined generation from 9.405 to 10.785 tokens/s, about 14.7%.

<a id="082"></a>
**082 · Language overhead** — Several host languages drove the same NPU program at about 73 tokens/s. The test did not rewrite the kernel in each language.

<a id="083"></a>
**083 · Four Gemma chats** — 4.4346 versus 4.4354 combined tokens/s. Sharing offered no material speed advantage here.

<a id="084"></a>
**084 · Kernel language comparison** — Used saved hidden states and reference scores to evaluate a low-level rewrite. Separate this from host overhead in 082.

<a id="085"></a>
**085 · Continuous Bonsai section** — One layer dropped from 39.13 to 35.86 ms. All 30 checked arrays matched. Full-model speed was not measured.

<a id="086"></a>
**086 · Selection safeguards** — Required matching local artifacts and previously checked full-model results before enabling shared paths.

<a id="087"></a>
**087 · Production checks** — Six Phoenix checks passed. Explicit batches used shared execution on the two LFM models and separate states on Gemma. Desktop chats did not automatically become four-way batches.

<a id="088"></a>
**088 · Project prompt size** — The initial project excerpt timed out in Auto. Filtering irrelevant files and reducing input were important before comparing compute paths.

<a id="089"></a>
**089 · Adaptive split** — A small NPU vocabulary share gave a 5.52 tokens/s baseline. This was a hybrid Bonsai test.

<a id="090"></a>
**090 · Sustained balance** — Aggressive scheduling gained 4.36% over the hybrid control, from 6.01 to 6.27 tokens/s.

<a id="091"></a>
**091 · Busy GPU relief** — Even when the Radeon was busy, extra offload did not establish lower total GPU work.

<a id="092"></a>
**092 · Independent overlap** — Concurrent output work improved the 090 control by 1.34%.

<a id="093"></a>
**093 · Time per token** — Unprofiled generation averaged 153.43 ms per step. Instrumentation itself raised the measured time.

<a id="094"></a>
**094 · Predict repeated text** — Bonsai could verify repeated continuations quickly. The gain depended on predictable material and was not general chat speed.

<a id="095"></a>
**095 · Small draft model** — A 230M draft and Bonsai verifier needed many more calls on scheduling than on repetition. Drafting costs must be recovered through accepted predictions.

<a id="096"></a>
**096 · Adaptive predictions** — The repetitive workload jumped from 6.70 to 25.58 tokens/s with fixed lookahead. Counting slowed down.

<a id="096.1"></a>
**096.1 · Radeon-only control** — Original 096a. Across five workloads Bionic Vulkan took 71.00 s plain or 64.25 with fixed lookahead. Phoenix adaptive took 71.71 s. Different builds prevent assigning the gap solely to NPU use.

<a id="097"></a>
**097 · Concurrency baseline** — Compared one, two, four and eight conversations. The four-chat controls for 098 were 80.02 and 10.79 combined tokens/s.

<a id="098"></a>
**098 · Paired workers** — LFM3 improved from 10.79 to 13.97 combined tokens/s with 136 of 136 matching checks. The first 230M variant matched only 124.

<a id="098.1"></a>
**098.1 · Corrected 230M arithmetic** — Restoring the reference accumulation order reached 124.31 combined tokens/s with all 136 checks matching. This is a short four-chat result.

<a id="099"></a>
**099 · Four-way reuse** — LFM3 dropped from 13.97 to 13.18 combined tokens/s. Pairs remained preferable.

<a id="100"></a>
**100 · Overlap transfers** — LFM3 stayed at about 13.97 combined tokens/s. No practical gain.

<a id="101"></a>
**101 · Skip unused work** — Removed calculations outside the useful range. Longer validation followed in 102.

<a id="102"></a>
**102 · Longer paired conversations** — LFM3 rose from 13.91 to 14.77 combined tokens/s. The 230M rate stayed near 123. Both matched their reference outputs.

<a id="103"></a>
**103 · 256-position workers** — At the 256-position budget the four-chat tests reached 111.73 and 14.09 combined tokens/s for 230M and LFM3.

<a id="104"></a>
**104 · 4,096-position workers** — LFM3 took about 1,296 seconds for the long group. All four answers contained the correct color, three gave it first. Capacity and responsiveness diverged.


## History

*105–135 · Faster prompts, corrections and runtime integration*

<a id="105"></a>
**105 · Chronological reuse** — Adapted the paired worker design to read four consecutive positions in one conversation. Larger groups scheduled several dependent passes.

<a id="106"></a>
**106 · Single-chat handoff** — Batched prompt work handed state to the normal writer. Summed time to first output fell from 52.02 to 37.02 seconds on five tasks.

<a id="107"></a>
**107 · Broader validation** — Longer prompts and complete answers showed a 29.2% reduction in the first-response measure.

<a id="108"></a>
**108 · Where the time went** — Waiting for the first output accounted for 45.6% of the measured total. Faster reading could address only part of the wait.

<a id="109"></a>
**109 · Live history** — Reusing 195 positions cut a date follow-up from 13.59 to 2.79 seconds while the worker remained loaded.

<a id="110"></a>
**110 · Save full state** — Restoring 192 positions cut one follow-up from 13.12 to 2.47 seconds. The full snapshot cost about 44 MiB.

<a id="111"></a>
**111 · Compact state** — Measured the cost of saving only relevant conversation state. The full reference needed 44.39 MiB and about 10.84 ms to save and restore.

<a id="112"></a>
**112 · Corrections** — An edit to the earlier prompt invalidated the saved prefix. Zero reuse was the correct result.

<a id="113"></a>
**113 · Long append** — On one 336-position prompt, restoring 192 saved positions cut total time from 20.35 to 12.50 seconds.

<a id="114"></a>
**114 · Session isolation** — Bound saved state to one conversation and imposed a 24 MiB cap. Unrelated chats must start clean.

<a id="115"></a>
**115 · Project replay** — A four-turn bakery installation conversation fell from 63.54 to 31.68 seconds. Follow-ups alone went from 52.62 to 20.74.

<a id="116"></a>
**116 · Phoenix integration** — Combining prompt batching and history recovery cut a six-response replay from 81.81 to 52.11 seconds. Text matched, including a missed sentence-count requirement.

<a id="117"></a>
**117 · Bionic history** — History reuse took 10.12 seconds on the eight-request screen. Same generated IDs. See 122 for repeated controls.

<a id="118"></a>
**118 · Bionic prompt settings** — Prompt tuning took 9.40 seconds on the same screen. A single sweep is preliminary.

<a id="119"></a>
**119 · Bionic parallel requests** — The parallel configuration took 10.08 seconds. Server slots and native NPU weight sharing are different mechanisms.

<a id="120"></a>
**120 · Bionic placement** — Changing device placement brought the mean to 4.54 seconds over two sweeps. This was the largest contributor.

<a id="121"></a>
**121 · Bionic predictions** — The prediction setting took 9.98 seconds on the screen. The combined runtime also needed a comparison without it.

<a id="122"></a>
**122 · Combined runtime** — Eight-request means were 15.16 s on 0.1.0, 9.97 on 0.6.1 and 5.00 with five changes. First-release NPU dispatch was unconfirmed.

<a id="122.1"></a>
**122.1 · Prediction disabled** — The final hybrid configuration averaged 4.61 s versus 3.94 on Radeon alone. Ranges overlapped. This was a benchmark of staged packs, not proof of an installed upgrade.

<a id="123"></a>
**123 · Return to NPU-only** — Prefix reuse reduced eight serial tasks from 77.34 to 46.15 seconds. Fresh prompts needed their own control.

<a id="124"></a>
**124 · Fresh prompt control** — Summed time to first output dropped from 77.80 to 57.84 seconds without relying on a previous conversation.

<a id="125"></a>
**125 · Tighter loops** — Total time moved from 67.94 to about 68.4 seconds. No practical advantage.

<a id="126"></a>
**126 · Vocabulary shortlist** — Time after first output fell from 9.70 to 8.73 seconds with different output lengths. That does not establish a comparable speedup.

<a id="127"></a>
**127 · Eight input positions** — Seven requests improved and one short code prompt regressed. The initial undersized scratch allocation failed validation.

<a id="128"></a>
**128 · Broader eight-position work** — The first design emitted a projection before its activation. The first mismatched layer identified the defect.

<a id="128.1"></a>
**128.1 · Corrected ordering** — Replayed only the corrected candidate. Eight fresh tasks fell from 67.04 to 61.97 seconds with exact token and stop matches.

<a id="129"></a>
**129 · Exact history** — Eight related requests took 35.34 seconds against the archived 61.97-second cold run. This is reuse, not faster cold computation.

<a id="130"></a>
**130 · Evidence selection** — Elapsed time fell to 33.34 seconds but only six of eight sequences matched. Changing context changes the task.

<a id="131"></a>
**131 · Single logical matrix** — The compiler split the eight-row expression into two four-row instructions with shared weights.

<a id="132"></a>
**132 · Explicit four-row instructions** — Kept the eight-position workload and wrote the two operations explicitly. Used as the comparison for 133.

<a id="133"></a>
**133 · Prepare once per session** — Nine requests fell from 93.24 to 58.45 seconds. Peak process memory increased from about 4,000 to 6,943 MiB.

<a id="134"></a>
**134 · Shared weight layout** — Nine requests used about 4,000 MiB again but took 70.92 versus 54.44 seconds in the matched 133 repeat. Both matched all nine references.

<a id="135"></a>
**135 · Feasibility screen** — A traffic-only replay took 2.82 seconds at best versus 3.27 for its reference. Removing arithmetic did not remove the cost of moving data.


## Silicon

*136–149 · The fifth column, arithmetic and bandwidth*

<a id="136"></a>
**136 · All twenty tiles** — One partition spanning columns zero through four ran four tiles per column. Seven changing inputs produced 140 correct tile results. This demonstrated access on this machine.

<a id="137"></a>
**137 · Twenty-tile traffic** — Replayed the earlier transfer pattern. More arithmetic units did not create proportional memory throughput.

<a id="138"></a>
**138 · Lossless transfer** — Reduced traffic by 8.47% with byte-exact reconstruction. Transfer-only rates did not establish model speed.

<a id="139"></a>
**139 · Include the calculation** — The matched transfer saved only 0.0184 ms. Unpacking inside the projection made the original GGUF blocks preferable.

<a id="140"></a>
**140 · Parallel math** — A projection fell from 3.248 to 0.853 ms, about 3.81 times faster. This was one calculation.

<a id="141"></a>
**141 · Full layer** — The optimized layer still took about 34 ms. Multiplying a projection gain by all layers would have overstated the benefit.

<a id="142"></a>
**142 · Independent memory paths** — All 50 tests passed. Performance gave 13.81 GB/s on one column and 36.84 on five. In Turbo, four reached 39.09 versus 38.54 on five. Individual columns were similar in isolation.

<a id="143"></a>
**143 · Dedicated unpacking column** — The original layer took 34.13 ms, separate unpacking took 146.88 and overlapping it took 127.82. Giving four tiles a helper role made this design slower.

<a id="144"></a>
**144 · Silicon characterization** — Tested one through twenty active tiles, all five power modes, direct arithmetic, local memory and communication. An initial normalization check differed by one fixed-point unit.

<a id="144.1"></a>
**144.1 · Validated sweep** — Allowed one unit only on two scalar checks and retained exact matrix checks. Reused the initial Default communication record. Turbo held 17.51 INT8 TOPS for about 20 seconds. The fastest individual integer launch across modes was 17.72 in Default.

<a id="145"></a>
**145 · Local decompression** — Early attempts encountered incompatible partition widths and a handoff failure. Neither produced a valid end-to-end comparison.

<a id="145.1"></a>
**145.1 · Aligned handoff** — The 200-position prompt took 56.50 seconds versus 7.94 on 128. Both checked outputs matched. Unpacking dominated this candidate.

<a id="145.2"></a>
**145.2 · Turbo repeat** — The same 200 positions took 56.59 seconds versus 7.95 for the control. Both checked outputs matched again.

<a id="146"></a>
**146 · Native weights on twenty tiles** — Moving the gate and up projections to twenty tiles while retaining eight elsewhere was about 0.7% slower than 128.

<a id="147"></a>
**147 · Shared RAM contention** — Eight and twenty tiles read 36.62 and 37.27 GB/s alone in this probe. Competing CPU traffic reduced the useful NPU rate. These are payload measurements.

<a id="148"></a>
**148 · Local pipeline** — A small 1.97% gain with eight matching answers and state checks. Useful as a control.

<a id="149"></a>
**149 · Sixteen-tile layout** — Prompt reading rose from 25.63 to 26.96 tokens/s. The larger change came from reorganizing work in 150.


## Answers

*150–167 · Feeding the tiles and finishing the conversation*

<a id="150"></a>
**150 · Parallel projections** — Reading 1,272 prompt positions fell from 47.19 to 31.76 seconds, reaching 40.05 prompt tokens/s.

<a id="150.1"></a>
**150.1 · Extra helpers** — On 912 matched prompt positions, two sixteen-tile runs reached 40.40 and 40.43 versus 40.36 for twenty. All state hashes matched.

<a id="151"></a>
**151 · Ten pairs** — The twenty-tile layout reached 40.19 prompt tokens/s on the matched subset. Extra pairs alone did not change the result materially.

<a id="152"></a>
**152 · Orientation** — Eight vertical pairs averaged 40.48 versus 40.50 for horizontal pairs. A 0.04% gap is a practical tie.

<a id="153"></a>
**153 · Equal work** — Balancing arithmetic across ten vertical pairs gave 32.88 prompt tokens/s. Equal work does not imply equal access to data.

<a id="153.1"></a>
**153.1 · Alternate routing** — Eight horizontal and two vertical pairs reached 32.90 prompt tokens/s, effectively tied with vertical. Five columns cannot all be covered by disjoint horizontal neighbors. The eight-pair control remained preferable.

<a id="154"></a>
**154 · Independent feeds** — The redesigned feed reached about 41.2 prompt tokens/s. The gain over 150 was about 1.8% in this comparison.

<a id="155"></a>
**155 · Double buffering** — 41.18 versus 41.17 prompt tokens/s. Overlapping transfers did not deliver the target.

<a id="156"></a>
**156 · Projection diagnosis** — Isolated gate and up calculations, traced shared versus dedicated pairs and checked outputs. This guided the arithmetic rewrite.

<a id="157"></a>
**157 · Fewer instructions** — Prompt rate increased from 41.08 to 56.64 tokens/s. Shared pairs reached 4.64 ms. This is prompt reading, not answer generation.

<a id="158"></a>
**158 · Complete conversations** — The first 256 prompt positions improved from 39.99 to 54.91 tokens/s. An initial console error and a capped booking answer required a targeted replay.

<a id="158.1"></a>
**158.1 · Longer booking reply** — Replayed the booking pair with a larger follow-up allowance. Six turns took 130.56 versus 127.28 seconds. All 728 output tokens matched, including the same instruction errors.

<a id="159"></a>
**159 · Faster answer generation** — Generation rose from 8.98 to 9.75 tokens/s. Six turns fell from 121.76 to 113.25 seconds, preserving all 728 tokens.

<a id="160"></a>
**160 · Twenty-tile writer** — The larger layout dropped to 7.83 versus 9.61 tokens/s. More parallel work increased overhead.

<a id="161"></a>
**161 · Remove duplicated work** — Layer zero was effectively tied at 3.55 versus 3.54 ms. The revised pipeline did not rescue the layout.

<a id="162"></a>
**162 · Native 8-bit layer** — One complete layer fell from 4.16 to 2.13 ms. This justified testing the entire model.

<a id="163"></a>
**163 · Native 8-bit LFM3** — After a memory preflight stop, separate processes measured 10.41 versus 16.02 generated tokens/s. Weight buffers fell from 3,344 to 1,678 MiB. All six replies finished and preserved core facts. Wording and length changed.

<a id="163.1"></a>
**163.1 · Converted-weight cache** — Phoenix initialization fell from 22.37 to 1.80 seconds. The cached path reproduced the 489 IDs from 163. A separate Bionic runtime test reached readiness in 6.74 seconds including file checks. Desktop selection was not tested.

<a id="163.2"></a>
**163.2 · Control in 164** — The eight-tile control reached 16.87 tokens/s in the twenty-tile comparison.

<a id="163.3"></a>
**163.3 · Control in 166** — A fresh control delivered 15.66 tokens/s and completed all six turns. This was the reference for mixed precision.

<a id="163.4"></a>
**163.4 · Control in 167** — The cached control delivered 16.51 tokens/s over 489 output tokens, finished six turns and loaded in 2.15 seconds.

<a id="164"></a>
**164 · Eight-bit on twenty tiles** — 16.79 versus 16.87 tokens/s for the eight-tile control. No meaningful gain.

<a id="165"></a>
**165 · Model traffic limit** — The packed weights accounted for 97% of scheduled bytes. A shortened transfer still needed about 35.88 GB/s to support 20 steps/s with computation. This is specific to this program.

<a id="166"></a>
**166 · Mixed four and eight bits** — Generation rose to 19.38 versus 15.66 tokens/s, yet six turns took 93.24 versus 86.52 seconds. Only four finished naturally. A 20-seat venue was chosen for 24 attendees. Rejected.

<a id="167"></a>
**167 · Combine reading, history and writing** — Paired reading from 098 via 105, snapshots from 115 and the 163 writer needed two weight layouts. Six turns took 95.89 versus 81.37 seconds, with 579 versus 489 tokens and 5,467 versus 2,015 MiB peak process memory. Keep 163 for this workload.

<a id="167.1"></a>
**167.1 · Interrupted appointment replay** — Cleared live state before the fourth turn. Restoring 209 positions cut the final turn from 18.85 to 9.00 seconds. Including startup, the whole replay improved from 33.86 to 31.25 seconds. The combined answer muddled two roles.

<a id="167.2"></a>
**167.2 · Performance arithmetic** — All twenty tiles. INT8 peak 17.81 TOPS, timed average 17.65. BF16 peak 7.56 TFLOPS, timed average 7.17. All checked outputs passed.

<a id="167.3"></a>
**167.3 · Turbo rematch** — INT8 peak 17.69 TOPS, timed average 17.54. BF16 peak 7.57 TFLOPS, timed average 6.96. No launch reached 18 TOPS. The driver warned on both switches. Readback verified Turbo and restoration to Default.


## Methods

### How to compare two results

1. **Match the workload.** Use the same checkpoint, precision, prompt, answer limit, context, power mode and number of conversations. Record the driver version and other active devices. Compare fresh loads separately from warm sessions.
2. **Verify execution.** Confirm actual device assignments and check power mode before and after timing. A busy engine does not tell you how many tiles were active. An installed backend does not prove every operation used it.
3. **Measure what the user waits for.** Report loading, time to first output, generation rate and total elapsed time. Include the number of generated tokens and natural stops. Record process memory separately from driver allocations.
4. **Check the answer.** Compare token IDs when equivalent arithmetic is expected. When changing precision, check facts, corrections, omissions, formatting and repetitions. A shorter answer can save time while failing the task.
5. **Keep failed results.** Preserve the control and record what changed, including invalid runs. A small difference in a single pass does not establish a repeatable advantage.

### Rechecking the arithmetic records

Experiments 167.2 and 167.3 reused 144's model-free programs on all five columns. Each precision had five warm-ups and four alternating blocks of about 2.5 seconds each. Every launch was checked. The arithmetic inputs were small, synthetic matrices reused in registers. Counting a multiply and an add as two operations, compute the timed average by dividing total operations by summed launch times, then divide by one trillion. A single-launch peak is sensitive to timer noise.

| Precision and mode | Timed launches | Best launch | Best block | Timed average | Including host checks |
| --- | ---: | ---: | ---: | ---: | ---: |
| INT8 TOPS · Performance | 1,024 | 17.805 | 17.665 | 17.650 | 17.527 |
| INT8 TOPS · Turbo | 1,024 | 17.692 | 17.555 | 17.545 | 17.387 |
| BF16 TFLOPS · Performance | 6,544 | 7.561 | 7.182 | 7.169 | 7.006 |
| BF16 TFLOPS · Turbo | 6,280 | 7.566 | 6.998 | 6.959 | 6.723 |

The BF16 test used small integer-valued inputs and floating-point accumulation. It does not measure general floating-point accuracy. These timings do not establish the chip's maximum frequency, energy efficiency or an absolute performance ceiling. The longer continuous run in 144 used a different window. Do not infer a universal ranking of power modes from one sweep.

### Sources and credit

The early foundation came from [Abhiram Jayasankar's Ryzen AI NPU Lab](https://github.com/AbhiramJayasankar/ryzenai-npu-lab/tree/a9531b8). Entries 001–012 include upstream work and reference measurements. They are not all independent reruns on this laptop. The local series builds on that work. See [Phoenix's experiment notes](https://github.com/MirakSalama/Phoenix-AI/tree/main/experiments) and the [runtime project](https://github.com/MirakSalama/phoenix-xdna1-runtime) for public implementation material. Some later runs are summarized from local records. This guide does not include private project data, model weights, chat transcripts, compiled programs or a full replication kit.

Thanks to the teams behind [MLIR-AIE and IRON](https://github.com/Xilinx/mlir-aie), [XRT](https://github.com/Xilinx/XRT), [llama.cpp](https://github.com/ggml-org/llama.cpp) and [ONNX Runtime](https://github.com/microsoft/onnxruntime). Model sources include [Liquid AI](https://huggingface.co/LiquidAI), [Google](https://huggingface.co/google) and [NVIDIA](https://huggingface.co/nvidia). These projects do not endorse the findings.

### Add a result or correction

[Open a research issue](https://github.com/MirakSalama/xdna-first-gen-is-alive/issues/new) with the experiment number, processor, operating system, driver, workload, control, measurements and correctness check. Explain what changed. A failed reproduction is useful. Please redact personal data and leave out model binaries, access keys and private prompts. For a repeat, use the next unused decimal suffix and link the original comparison.

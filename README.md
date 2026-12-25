# Phoenix AI — Local chat on AMD XDNA 1

[Personal website](https://miraksalama.github.io/) · [Project page](https://miraksalama.github.io/phoenix-ai/)

## Research update · 25 December 2026

The offline dictation check used a CPU frontend and decoder with a Phoenix NPU encoder. Under RTX load the median fell from 1.187 to 0.482 seconds at identical text on two fictional clips. Full desktop verification of the separate Core candidate remains open. No new runtime release or change to defaults.

[Experiments 242–243](https://miraksalama.github.io/silicon-lab/results.html#delivery) · In four matched rounds, a staged worker delivered Qwen text to the Phoenix AI client callback 22.4% sooner than RC12. Full replies finished 6.1% sooner. Qwen scored 5/8 on both builds. This headless test does not verify window rendering or change installed apps.

[Experiments 238–241](https://miraksalama.github.io/silicon-lab/results.html#comparisons) measured faster INT4 streaming, 16-worker attention and two LFM3 projections. Offline dictation under RTX load fell from 1.467 to 0.721 seconds across four synthetic voices. Full-model throughput remains unverified. These tests change no runtime defaults.

[Silicon Lab 227–243](https://miraksalama.github.io/silicon-lab/results.html) · [Windows XRT starter](https://github.com/MirakSalama/xdna-first-gen-is-alive/blob/main/results/234/RESULTS.md) · [Development QA](https://github.com/MirakSalama/xdna-first-gen-is-alive/blob/main/results/rc12.md) · [Credits and licenses](https://github.com/MirakSalama/xdna-first-gen-is-alive/blob/main/results/SOURCES.md)

## Published runtime

[Browse experiments 001-167](EXPERIMENTS.md) | [XDNA First Gen Is Alive research wiki](https://github.com/MirakSalama/xdna-first-gen-is-alive)

[![CI on main](https://github.com/MirakSalama/Phoenix-AI/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/MirakSalama/Phoenix-AI/actions/workflows/ci.yml?query=branch%3Amain)

## Ternary Bonsai on AMD XDNA 1

In Windows chat, select Manual mode, NPU and a registered Bonsai model. The app reads the GGUF from the shared Bionic library. It leaves file ownership and updates to Bionic.

Phoenix Core, Phoenix AI and Bionic returned identical token IDs on one shared prompt per model. Generation ranged from 5.50–5.55 tokens/s for 2B to 0.61 tokens/s for 27B. These are NPU-only text results with 16 compute tiles. This source update requires the matching checkpoints, runtime and compiled NPU programs.

[Validation results](https://github.com/MirakSalama/phoenix-core/blob/main/Phoenix%20Core/qa/bonsai226/RESULTS.md) · [Bonsai experiments](https://github.com/MirakSalama/xdna-first-gen-is-alive#219) · [Replay the recurrent update](https://miraksalama.github.io/silicon-lab/#226)


## Phoenix Core 1.0 for desktop and terminal

The Windows app and [terminal](apps/phoenix_terminal/) can use [Phoenix Core 1.0](https://github.com/MirakSalama/phoenix-core) for NPU text chat. The terminal can start a local worker on demand or use an explicitly configured gateway. The desktop keeps manual CPU and GPU choices. This source update is separate from the portable preview download.

Phoenix AI and Bionic returned matching answers on both turns of the LFM3 check. [Validation and limits](https://github.com/MirakSalama/phoenix-core/blob/main/Phoenix%20Core/qa/consolidation-1.0/RESULTS.md).

## Project overview

**Local AI that puts every chip to work.**

Phoenix AI is an experimental **local AI chat and voice app for Windows** built around the **first-generation AMD XDNA 1 NPU** in Ryzen AI Phoenix and Hawk Point laptops. It started as a way to put an overlooked, “orphaned” laptop NPU to work.

**Try it on Windows x64.** [Download the portable preview](https://github.com/MirakSalama/Phoenix-AI/releases/tag/v0.1.0-preview.1) and follow the [first-run instructions](dist/README.md). Download chat and voice models separately using the included helper. [Share your hardware and test results](https://github.com/MirakSalama/Phoenix-AI/discussions/4).

## Acknowledgments

Phoenix AI owes its start to **Abhiram Jayasankar and [Ryzen AI NPU Lab](https://github.com/AbhiramJayasankar/ryzenai-npu-lab)**. The lab's original [LFM2.5 230M NPU engine](https://github.com/AbhiramJayasankar/ryzenai-npu-lab/blob/a9531b8/experiments/010_x8_engine.md) became Phoenix's first chat worker. Its [NPU Dictate app](https://github.com/AbhiramJayasankar/ryzenai-npu-lab/tree/a9531b8/apps/npu_dictate) and [Parakeet encoder experiments](https://github.com/AbhiramJayasankar/ryzenai-npu-lab/blob/a9531b8/experiments/012_all_npu_encoder.md) provided the foundation for local dictation. Thank you for publishing the code, measurements, and work it took to make both run on first-generation XDNA.

Thanks to the [MLIR-AIE](https://github.com/Xilinx/mlir-aie), [AMD IRON](https://github.com/amd/IRON), and [XRT](https://github.com/Xilinx/XRT) teams for making the NPU programmable, [Liquid AI](https://huggingface.co/LiquidAI/LFM2.5-230M) for the model behind that first worker, and [llama.cpp](https://github.com/ggml-org/llama.cpp) for the CPU and GPU runners.

## AMD Ryzen AI and XDNA 1 support

- **Local LLM chat on the NPU.** Phoenix runs LFM2.5 230M on AMD XDNA 1 using custom IRON and XRT programs.
- **Local voice.** Parakeet handles speech-to-text with an XDNA 1 encoder or a CPU fallback. Kokoro handles text-to-speech on the CPU.
- **CPU and GPU workers.** Phoenix can combine work across the NPU, CPU, integrated GPU, and discrete GPU in one turn. Phoenix Breath shows how much room remains in each active worker’s context.

The experiment reports document the model, backend, and test hardware for each run. See [AMD’s Ryzen AI support notes](https://ryzenai.docs.amd.com/en/latest/relnotes.html) for supported processor and driver combinations.

## Experiments

The [experiment index](experiments/README.md) includes runnable probes, measurements, and notes from the original NPU bring-up through four-device scheduling. Recorded results include failed and inconclusive runs. Measurements apply to the listed hardware, models, and workloads.

- [All-NPU text generation](experiments/010_x8_engine.md) and [Parakeet dictation](experiments/012_all_npu_encoder.md)
- [Shared GPU sessions](experiments/013_shared_sessions.md) and [four-device parallel and relay work](experiments/014_collaborative_workers.md)
- [Four-worker workbook verification](experiments/022_workbook_verification.md), including the test files and prompt
- [Early desktop benchmark comparison](Bench_old_vs_new.png) across the four models and four devices

## Build and run

The Windows UI lives in `apps/npu_chat_winui`. Python runners, custom NPU kernels, benchmarks, and their setup notes live under `experiments`. `Run-Phoenix-AI.bat` starts the development app once its local runtime and base model are set up. See [NPU chat setup](experiments/010_handoff.md) for the development environment and [portable packaging](scripts/package-phoenix.ps1) for the Windows release layout.

Model weights, SDKs, built runtimes, caches, and local user data are kept outside the source snapshot. The [model download helper](scripts/portable/Downloadables.md) installs starter chat and voice assets and optional models. The portable preview includes the compiled XDNA 1 programs for LFM2.5 230M. Other models need matching NPU programs and checkpoints to run on the NPU.

In **Models & Tools → Manage Models**, use **Check for updates** to compare chat models, D1, Parakeet, and Kokoro against publisher metadata. Phoenix reports differences and flags voice or NPU updates that need a new compatible bundle. Checking versions leaves installed files in place.

## References

See the [project and experiment references](REFERENCES.md) for upstream code, model cards and conversions, benchmark data, libraries, and services. The [Ryzen AI NPU Lab license](LICENSES/ryzenai-npu-lab.txt) and [portable third-party notices](scripts/portable/Third-party%20notices.md) record copyright and license information.

## License

The original software by Karim Salama is available under the [MIT license](LICENSE). Upstream code, model weights, and bundled dependencies retain their own licenses and notices. See the [Ryzen AI NPU Lab license](LICENSES/ryzenai-npu-lab.txt), [portable third-party notices](scripts/portable/Third-party%20notices.md), and [project references](REFERENCES.md).

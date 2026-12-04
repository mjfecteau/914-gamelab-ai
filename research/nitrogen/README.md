# NitroGen research quarantine

Reviewed 2026-12-04. [Official model card](https://huggingface.co/nvidia/NitroGen) describes a vision-to-gamepad agent and points to the [MineDojo implementation](https://github.com/MineDojo/NitroGen). Its supplied player currently targets Windows processes. Neither ARM64 deployment nor gameplay performance on the four 914 games has been demonstrated here.

The [governing weight license](https://developer.download.nvidia.com/licenses/NVIDIA-OneWay-Noncommercial-License-22Mar2022.pdf), section 3.3, limits use to noncommercial research or evaluation. The separate backbone or repository license does not override the checkpoint terms.

No weights were downloaded or executed. The production registry rejects NitroGen. Do not mount this research directory, checkpoint, output demonstrations, or derivatives into commercial serving or training. A future evaluation must use a dedicated Windows VM, synthetic or separately approved game data, no credentials, no customer data, no public service, and a separately recorded checkpoint hash, dependency audit, resource cap, and evaluation receipt. Commercial incorporation requires appropriate permission first.

Research questions: action mapping fidelity, frame-to-action latency, neutral controls, recovery, model memory, Windows input permissions, gamepad vs keyboard suitability, provenance restrictions on demonstrations. These remain research questions, not measured results.

# Third-party components

No third-party model weights are bundled. Install dependencies from their official registries and retain their actual installed license files when distributing a packaged product. This is a component inventory, not a clearance of arbitrary customer assets or future weights.

| Component | Intended role | Terms / current gate |
|---|---|---|
| NVIDIA Qwen3.8-27B NVFP4 | Primary strategic VLM | [Apache-2.0 model card](https://huggingface.co/nvidia/Qwen3.8-27B-NVFP4); not installed here |
| NVIDIA vLLM container | GB10 inference | [Exact NVIDIA recipe](https://github.com/NVIDIA/local-ai-inference-recipes/blob/main/models/qwen/qwen3.8-27b/dgx-spark/linux/vllm/128gb/nvfp4/recipe.yaml); image digest / revision / runtime tests required |
| YOLOX | Object detection | [Apache-2.0 code](https://github.com/Megvii-BaseDetection/YOLOX/blob/main/LICENSE); each ONNX checkpoint and training-data rights must be reviewed; no weights installed |
| BGE-M3 | Historical retrieval | [MIT model card](https://huggingface.co/BAAI/bge-m3); adapter supplied; endpoint absent |
| NitroGen | Isolated research only | [Noncommercial checkpoint terms](https://developer.download.nvidia.com/licenses/NVIDIA-OneWay-Noncommercial-License-22Mar2022.pdf); commercially blocked, no weights downloaded |
| Mistral Small 3.2 | Existing MSI compatibility test only | [Apache-2.0 upstream card](https://huggingface.co/mistralai/Mistral-Small-3.2-24B-Instruct-2506); existing Ollama GGUF must retain provenance before release |
| Playwright | Browser automation | Apache-2.0; browser and FFmpeg distributions have additional notices |
| FastAPI / Pydantic | Control plane | MIT; see exact installed distributions |
| OpenCV | Visual analysis | Apache-2.0 for current releases; retain distribution notices |
| PostgreSQL / pgvector | Persistent knowledge | PostgreSQL License; ARM64 image must be verified before installation |
| PyTorch / Gymnasium / Stable-Baselines3 / PEFT | Optional training | Separate dependency terms; not installed in the GameLab MSI runtime |
| python-chess / Stockfish | Chess oracles | GPL-3.0 components; Stockfish is a separate process. No Stockfish binary is bundled or installed; distribution needs GPL notices/source compliance |

Historical game art, source, screenshots and recordings remain private. Intake records default to rights review and quarantine. A source reference does not establish commercial training rights.

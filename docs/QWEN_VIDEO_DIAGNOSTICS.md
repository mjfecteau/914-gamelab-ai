# Bounded supplemental video transport controls

`scripts/diagnose_qwen_video_transport.py` is plan-only by default. It describes
the proposed transports and sends no inference requests without `--execute`.

Execution requires a regular receipt for the exact pinned primary model,
recorded metrics for all 18 QA cases, a running model and the explicit
`post_baseline_diagnostics` hold. The helper rechecks these conditions before
each request. Its output is separate from the primary QA measurements.

Given the synthetic red/blue fixture and its opposite-order companion, the
helper attempts four controls once: two JPEG-sequence `video_url` requests and
two ordered-image requests. Frames are decoded locally with existing FFmpeg;
the JPEG-sequence format follows the
[vLLM multimodal API](https://docs.vllm.ai/en/stable/features/multimodal_inputs/).
Each request is bounded to 30 seconds; the complete diagnostic is bounded to
180 seconds. Source, frame and request hashes, answers and errors are recorded
incrementally. Media payloads are omitted from diagnostic output.

```sh
python scripts/diagnose_qwen_video_transport.py \
  --execute --run-dir PRIVATE_ACTIVE_RUN \
  --video-fixture PRIVATE_FIXTURES/red-blue.mp4 \
  --output NEW_PRIVATE_REPORT.json
```

Both transports are explicitly labelled as client-decoded frames. Passing
these narrow synthetic controls does not qualify native MP4 decoding, gameplay
video accuracy or a trained model. Actual workstation observations and model
measurements belong in private run receipts.

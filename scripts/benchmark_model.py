"""Evaluate a local provider on a versioned labelled JSONL, keeping absent metrics null."""
import argparse
import json
import statistics
import sys
import time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from gamelab.models import LocalModel, commercial_model
from gamelab.domain import digest,now


def main():
    p=argparse.ArgumentParser();p.add_argument("dataset",type=Path);p.add_argument("--output",type=Path,required=True)
    p.add_argument("--endpoint",default=None);p.add_argument("--model",default="nvidia/Qwen3.8-27B-NVFP4")
    args=p.parse_args();entry=commercial_model(args.model);model=LocalModel(args.endpoint,args.model)
    cases=[json.loads(line) for line in args.dataset.read_text().splitlines() if line.strip()]
    measured=[];latencies=[];tp=fp=fn=tn=0
    for row in cases:
        if row.get("reviewed") is not True:raise SystemExit("Benchmark labels must be reviewed")
        image=Path(row["image"]).read_bytes() if row.get("image") else None
        response,latency=model.chat(row["prompt"]+' Return JSON: {"defect":true|false,"explanation":"..."}',[image] if image else None)
        text=response["choices"][0]["message"]["content"]
        try:prediction=json.loads(text)["defect"];valid=type(prediction) is bool
        except (ValueError,KeyError):prediction=None;valid=False
        actual=row["defect"]
        tp+=int(valid and prediction and actual);fp+=int(valid and prediction and not actual)
        fn+=int(actual and (not valid or not prediction));tn+=int(valid and not prediction and not actual)
        measured.append({"id":row["id"],"prediction":prediction,"expected":actual,"valid":valid,"latency_seconds":latency,"usage":response.get("usage"),"response_text":text})
        latencies.append(latency)
    result={"created":now(),"model":args.model,"license":entry["license"],"dataset_sha256":digest(cases),"cases":measured,
            "accuracy":(tp+tn)/len(cases) if cases else None,"false_positive_rate":fp/(fp+tn) if fp+tn else None,
            "defect_recall":tp/(tp+fn) if tp+fn else None,"mean_latency_seconds":statistics.mean(latencies) if latencies else None,
            "invalid_response_rate":sum(not x["valid"] for x in measured)/len(measured) if measured else None,"gpu_memory_bytes":None,"gameplay_performance":None,"scope":"labelled offline QA classification, not complete gameplay"}
    args.output.parent.mkdir(parents=True,exist_ok=True);args.output.write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))


if __name__=="__main__":main()

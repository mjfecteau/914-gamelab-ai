"""Offline local-checkpoint SFT / LoRA / NF4 QLoRA. No downloads or automatic training."""
import argparse
import hashlib
import json
import os
import platform
import time
from pathlib import Path


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--method",choices=["sft","lora","qlora"],default="lora")
    parser.add_argument("--max-steps",type=int,default=100)
    parser.add_argument("--execute",action="store_true")
    args=parser.parse_args()
    manifest=json.loads((args.dataset/"manifest.json").read_text())
    if not manifest.get("training_ready"):
        raise SystemExit("Training blocked: reviewed train, validation and held-out test splits are required")
    if not args.base.is_dir():
        raise SystemExit("Base checkpoint must be local; this workflow does not download weights")
    config=json.loads((args.base/"config.json").read_text())
    if config.get("quantization_config") and args.method != "qlora":
        raise SystemExit("Use an unquantized trainable base. The NVFP4 serving checkpoint is not assumed trainable.")
    if args.method=="qlora" and config.get("quantization_config"):
        raise SystemExit("QLoRA uses a supported base quantized to NF4 at load time, not the mixed NVFP4 serving weights")
    plan={"initiative":"GameLab-1","method":args.method,"base":str(args.base),"dataset":manifest,
          "max_steps":args.max_steps,"status":"validated_plan_not_trained","architecture":platform.machine()}
    if not args.execute:
        print(json.dumps(plan,indent=2));return
    if manifest.get("counts",{}).get("train",0) < 100:
        raise SystemExit("Training blocked: fewer than 100 reviewed training records; curate useful evidence before spending GPU time")
    import torch
    from datasets import load_dataset
    from transformers import AutoModelForCausalLM,AutoTokenizer,Trainer,TrainingArguments,DataCollatorForLanguageModeling
    if not torch.cuda.is_available():
        raise SystemExit("Training requires the dedicated MSI CUDA environment; no silent Mac/CPU fallback")
    major,minor=torch.cuda.get_device_capability()
    if (major,minor)<(12,0) or platform.machine() not in {"aarch64","arm64"}:
        raise SystemExit("This recipe targets the verified MSI ARM64 Blackwell environment")
    kwargs={"local_files_only":True,"trust_remote_code":False,"torch_dtype":torch.bfloat16}
    if args.method=="qlora":
        import bitsandbytes
        from transformers import BitsAndBytesConfig
        kwargs["quantization_config"]=BitsAndBytesConfig(load_in_4bit=True,bnb_4bit_quant_type="nf4",bnb_4bit_compute_dtype=torch.bfloat16)
        kwargs["device_map"]={"":0}
    tokenizer=AutoTokenizer.from_pretrained(args.base,local_files_only=True,trust_remote_code=False)
    if tokenizer.pad_token is None:tokenizer.pad_token=tokenizer.eos_token
    model=AutoModelForCausalLM.from_pretrained(args.base,**kwargs)
    if args.method in {"lora","qlora"}:
        from peft import LoraConfig,get_peft_model,prepare_model_for_kbit_training
        if args.method=="qlora":model=prepare_model_for_kbit_training(model)
        model=get_peft_model(model,LoraConfig(r=16,lora_alpha=32,lora_dropout=.05,target_modules="all-linear",task_type="CAUSAL_LM"))
    data=load_dataset("json",data_files={"train":str(args.dataset/"train.jsonl"),"validation":str(args.dataset/"validation.jsonl")})
    def encode(row):
        text=tokenizer.apply_chat_template(row["messages"],tokenize=False,add_generation_prompt=False)
        return tokenizer(text,max_length=2048,truncation=True)
    data=data.map(encode,remove_columns=data["train"].column_names)
    args.output.mkdir(parents=True,exist_ok=False)
    torch.cuda.reset_peak_memory_stats();start=time.monotonic()
    trainer=Trainer(model=model,args=TrainingArguments(output_dir=str(args.output),max_steps=args.max_steps,
        per_device_train_batch_size=1,gradient_accumulation_steps=8,learning_rate=2e-5,bf16=True,
        logging_steps=5,save_steps=50,report_to=[],seed=914),train_dataset=data["train"],eval_dataset=data["validation"],
        data_collator=DataCollatorForLanguageModeling(tokenizer,mlm=False))
    result=trainer.train();evaluation=trainer.evaluate();trainer.save_model();tokenizer.save_pretrained(args.output)
    receipt={**plan,"status":"trained_pending_heldout_gameplay_evaluation","training":result.metrics,"validation":evaluation,
             "seconds":time.monotonic()-start,"peak_cuda_allocated_bytes":torch.cuda.max_memory_allocated(),
             "base_config_sha256":hashlib.sha256((args.base/"config.json").read_bytes()).hexdigest(),
             "heldout_test_used_for_training":False}
    (args.output/"training-receipt.json").write_text(json.dumps(receipt,indent=2))
    print(json.dumps(receipt,indent=2))


if __name__=="__main__":main()

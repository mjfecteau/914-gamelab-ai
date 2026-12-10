"""Bounded Qwen27B LoRA experiment on the existing game-QA A100; no rental lifecycle changes."""
from __future__ import annotations
import argparse
import datetime
import json
import math
import os
import random
import resource
import time
import traceback
from pathlib import Path

from gamelab.cloud_pilot import assistant_only_example, grade, rubric_met, sha, training_review_matches


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--root',type=Path,required=True)
    p.add_argument('--execute-experimental',action='store_true')
    p.add_argument('--max-length',type=int,default=2048)
    p.add_argument('--generation-batch-size',type=int,default=2)
    p.add_argument('--max-new-tokens',type=int,default=512)
    a=p.parse_args();root=a.root
    config=json.loads((root/'config.json').read_text());manifest=json.loads((root/'data/manifest.json').read_text())
    if not a.execute_experimental or not manifest.get('experimental_use_authorized_by_user'):
        print(json.dumps({'status':'plan_only','config':config,'data':manifest},indent=2));return
    if (root/'receipts/job-result.json').exists():raise RuntimeError('Existing job result; reconcile rather than repeat a paid run')
    started=time.monotonic()
    created=datetime.datetime.fromisoformat(config['created_at']).timestamp()
    deadline=max(0,config['max_job_wall_seconds']-(time.time()-created))
    state={'started_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'phase':'preflight','status':'running',
           'model':config['model'],'revision':config['revision'],'format':'BF16 training base, not NVIDIA NVFP4 serving',
           'license':config['license'],'data_manifest_sha256':sha(root/'data/manifest.json'),
           'model_training_performed':False,'optimizer_steps':0,'scope':'editorial_text_qa_instruction_pilot',
           'false_positive_rate':None,'runtime_defect_accuracy':None,'gameplay_performance':None,
           'instance_id':config['cloud_instance'],'other_instance_untouched':config['other_instance_do_not_use'],
           'remaining_wall_budget_seconds_at_launch':deadline,
           'hyperparameters':{'seed':914,'epochs':1,'rank':8,'alpha':16,'dropout':0.05,'learning_rate':2e-5,'gradient_accumulation':8,'max_length':a.max_length}}
    torch=None;model=None
    def save():
        state['elapsed_seconds']=time.monotonic()-started
        tmp=root/'receipts/job-result.tmp';tmp.write_text(json.dumps(state,indent=2));tmp.replace(root/'receipts/job-result.json')
    def phase(name):
        state['phase']=name;save();print(json.dumps({'phase':name,'elapsed_seconds':round(time.monotonic()-started,1)}),flush=True)
    def check_time():
        if time.monotonic()-started>deadline-120:raise TimeoutError('Pilot time budget reached; no further work scheduled')
    try:
        import torch
        from transformers import AutoModelForImageTextToText,AutoTokenizer
        from peft import LoraConfig,get_peft_model
        torch.set_num_threads(8);torch.manual_seed(914);random.seed(914)
        check_time()
        if not torch.cuda.is_available() or torch.cuda.get_device_capability()!=(8,0):raise RuntimeError('This isolated recipe is qualified only for the selected A100')
        if 'A100' not in torch.cuda.get_device_name():raise RuntimeError('Wrong GPU')
        free,total=torch.cuda.mem_get_info();state['gpu']={'name':torch.cuda.get_device_name(),'free_before_bytes':free,'total_bytes':total,'torch':torch.__version__,'cuda':torch.version.cuda}
        if free<72*2**30:raise RuntimeError('Insufficient A100 headroom; do not displace another job')
        x=torch.ones((16,16),device='cuda',dtype=torch.bfloat16);y=x@x
        if float(y[0,0])!=16.0:raise RuntimeError('BF16 CUDA check failed')
        del x,y;torch.cuda.empty_cache()
        data={}
        for split in ['train','validation','test']:
            file=root/'data'/f'{split}.jsonl'
            if sha(file)!=manifest['sha256'][split]:raise RuntimeError('Data hash mismatch')
            data[split]=[json.loads(l) for l in file.read_text().splitlines()]
        if len(data['train'])<100:raise RuntimeError('Insufficient reviewed-source pilot records')
        checkpoint=Path(json.loads((root/'receipts/download-complete.json').read_text())['checkpoint'])
        cfg=json.loads((checkpoint/'config.json').read_text())
        if cfg.get('quantization_config'):raise RuntimeError('This recipe requires the pinned unquantized training base')
        phase('loading_pinned_base')
        tokenizer=AutoTokenizer.from_pretrained(checkpoint,local_files_only=True,trust_remote_code=False)
        if tokenizer.pad_token_id is None:tokenizer.pad_token=tokenizer.eos_token
        tokenizer.padding_side='left'
        encoded={split:[assistant_only_example(tokenizer,r['messages'],a.max_length) for r in rows] for split,rows in data.items()}
        state['token_lengths']={k:{'max':max(len(x['input_ids']) for x in v),'examples':len(v)} for k,v in encoded.items()}
        # Transformers 5 enables optional Hub kernels by default. Keep this
        # offline experiment on the installed PyTorch implementations.
        model=AutoModelForImageTextToText.from_pretrained(checkpoint,dtype=torch.bfloat16,device_map={'':0},attn_implementation='sdpa',use_kernels=False,local_files_only=True,trust_remote_code=False)
        state['loaded_cuda_allocated_bytes']=torch.cuda.memory_allocated()
        def batch(items):
            length=max(len(x['input_ids']) for x in items)
            return {k:torch.tensor([([tokenizer.pad_token_id]*(length-len(x[k]))+x[k] if k=='input_ids' else [(-100 if k=='labels' else 0)]*(length-len(x[k]))+x[k]) for x in items],device='cuda') for k in ['input_ids','attention_mask','labels']}
        def loss_on(split):
            model.eval();weighted=0.0;tokens=0
            with torch.no_grad():
                for item in encoded[split]:
                    check_time();b=batch([item]);n=int((b['labels']!=-100).sum())
                    loss=model(**b,use_cache=False).loss
                    if not torch.isfinite(loss):raise RuntimeError('Non-finite evaluation loss')
                    weighted+=float(loss)*n;tokens+=n
            return {'assistant_token_nll':weighted/tokens,'assistant_tokens':tokens,'examples':len(encoded[split])}
        def evaluate(split,label):
            phase(label);model.eval();torch.cuda.reset_peak_memory_stats();results=[];began=time.monotonic()
            output=root/'receipts'/f'{label}.jsonl'
            if output.exists():raise RuntimeError('Refusing to overwrite evaluated cases')
            with output.open('w') as stream,torch.no_grad():
                for at in range(0,len(data[split]),a.generation_batch_size):
                    check_time();subset=data[split][at:at+a.generation_batch_size]
                    prompts=[tokenizer.apply_chat_template(r['messages'][:-1],tokenize=False,add_generation_prompt=True,enable_thinking=False) for r in subset]
                    inputs=tokenizer(prompts,return_tensors='pt',padding=True,add_special_tokens=False).to('cuda')
                    torch.cuda.synchronize();start=time.monotonic()
                    generated=model.generate(**inputs,do_sample=False,max_new_tokens=a.max_new_tokens,pad_token_id=tokenizer.pad_token_id,eos_token_id=tokenizer.eos_token_id,use_cache=True)
                    torch.cuda.synchronize();seconds=time.monotonic()-start
                    answers=tokenizer.batch_decode(generated[:,inputs['input_ids'].shape[1]:],skip_special_tokens=True)
                    for within,(r,answer) in enumerate(zip(subset,answers)):
                        expected=json.loads(r['messages'][-1]['content'])
                        continuation=generated[within,inputs['input_ids'].shape[1]:]
                        token_count=int((continuation!=tokenizer.pad_token_id).sum())
                        capped=token_count>=a.max_new_tokens and not bool((continuation==tokenizer.eos_token_id).any())
                        result={'id':r['id'],'project':r['project'],'response':answer,'generated_tokens':token_count,'hit_generation_limit':capped,'batch_wall_seconds':seconds,'batch_size':len(subset),**grade(answer,expected)}
                        results.append(result);stream.write(json.dumps(result,ensure_ascii=False)+'\n');stream.flush()
                    print(json.dumps({'phase':label,'cases':len(results),'total':len(data[split])}),flush=True)
            n=len(results)
            return {'cases':n,'valid_schema_rate':sum(r['valid_schema'] for r in results)/n,'editorial_evidence_status_agreement':sum(r['evidence_status_correct'] for r in results)/n,'completion_status_accuracy':sum(r['completion_status_correct'] for r in results)/n,'truncated_cases':sum(r['hit_generation_limit'] for r in results),'max_new_tokens':a.max_new_tokens,'wall_seconds':time.monotonic()-began,'amortized_seconds_per_case':(time.monotonic()-began)/n,'peak_cuda_allocated_bytes':torch.cuda.max_memory_allocated(),'peak_cuda_reserved_bytes':torch.cuda.max_memory_reserved()}
        state['baseline_validation_loss']=loss_on('validation')
        state['baseline_validation']=evaluate('validation','baseline-validation')
        if state['baseline_validation']['truncated_cases'] and a.max_new_tokens<768:
            state['baseline_validation_initial_budget']=state['baseline_validation']
            a.max_new_tokens=768
            state['baseline_validation']=evaluate('validation','baseline-validation-longer-budget')
        # Selection uses validation only. The sealed test split cannot decide whether to train.
        should_train=not rubric_met(state['baseline_validation'])
        state['training_decision']={'train':should_train,'rule':'Train only when the validation schema/completion rubric is unmet; provisional editorial-status agreement is diagnostic, not a reason to train. One epoch and hyperparameters fixed before held-out evaluation.'}
        state['baseline_test']=evaluate('test','baseline-test');save()
        if not should_train:
            state['status']='baseline_meets_narrow_pilot_rubric_training_not_needed';phase('complete');return
        if not training_review_matches(manifest):
            state['status']='baseline_complete_training_blocked_unreviewed_supervision'
            state['training_blocker']='Training targets and commercial training rights require human adjudication bound to this training split hash; upload authorization alone is insufficient.'
            phase('complete');return
        phase('attaching_language_only_lora')
        target_modules=[name for name,module in model.named_modules() if isinstance(module,torch.nn.Linear) and 'language_model' in name and name.endswith(('q_proj','k_proj','v_proj','o_proj','gate_proj','up_proj','down_proj','in_proj_qkv','in_proj_z','in_proj_ba','out_proj'))]
        if not target_modules:raise RuntimeError('No qualified language-only LoRA targets found')
        model=get_peft_model(model,LoraConfig(r=8,lora_alpha=16,lora_dropout=0.05,target_modules=target_modules,task_type='CAUSAL_LM'))
        trainable=[(n,p) for n,p in model.named_parameters() if p.requires_grad]
        if not trainable or any('visual' in n or 'vision' in n for n,_ in trainable):raise RuntimeError('Unexpected vision/trainable parameters')
        state['trainable_parameters']=sum(p.numel() for _,p in trainable);state['lora_target_count']=len(target_modules)
        model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={'use_reentrant':False});model.enable_input_require_grads()
        model.config.use_cache=False
        if hasattr(model.config,'text_config'):model.config.text_config.use_cache=False
        optimizer=torch.optim.AdamW([p for _,p in trainable],lr=2e-5,weight_decay=0.01)
        phase('training_one_epoch');model.train();torch.cuda.empty_cache();torch.cuda.reset_peak_memory_stats()
        order=list(range(len(encoded['train'])));random.Random(914).shuffle(order)
        optimizer.zero_grad(set_to_none=True);loss_sum=0.0;train_start=time.monotonic()
        with (root/'receipts/training-loss.jsonl').open('w') as log:
            for i,index in enumerate(order):
                check_time();b=batch([encoded['train'][index]])
                with torch.autocast('cuda',dtype=torch.bfloat16):loss=model(**b,use_cache=False).loss
                if not torch.isfinite(loss):raise RuntimeError('Non-finite training loss')
                (loss/8).backward();loss_sum+=float(loss.detach())
                if i==0 and not any(p.grad is not None and torch.isfinite(p.grad).all() and bool(p.grad.abs().sum()>0) for _,p in trainable):
                    raise RuntimeError('LoRA gradient smoke test failed')
                if (i+1)%8==0 or i+1==len(order):
                    torch.nn.utils.clip_grad_norm_([p for _,p in trainable],1.0)
                    optimizer.step();optimizer.zero_grad(set_to_none=True)
                    state['optimizer_steps']+=1;state['model_training_performed']=True
                    line={'optimizer_step':state['optimizer_steps'],'examples_seen':i+1,'mean_loss_so_far':loss_sum/(i+1),'cuda_allocated_bytes':torch.cuda.memory_allocated()}
                    log.write(json.dumps(line)+'\n');log.flush();save();print(json.dumps(line),flush=True)
        torch.cuda.synchronize()
        state['training']={'epochs':1,'examples_seen':len(order),'optimizer_steps':state['optimizer_steps'],'mean_microbatch_loss':loss_sum/len(order),'wall_seconds':time.monotonic()-train_start,'peak_cuda_allocated_bytes':torch.cuda.max_memory_allocated(),'peak_cuda_reserved_bytes':torch.cuda.max_memory_reserved()}
        phase('saving_experimental_adapter')
        adapter=root/'adapters/gamelab-1-qwen27b-lora-experimental'
        model.save_pretrained(adapter,safe_serialization=True);tokenizer.save_pretrained(adapter)
        ac=adapter/'adapter_config.json';acfg=json.loads(ac.read_text())
        acfg['base_model_name_or_path']=config['model'];acfg['revision']=config['revision'];ac.write_text(json.dumps(acfg,indent=2))
        license_file=checkpoint/'LICENSE'
        if license_file.exists():(adapter/'BASE_LICENSE').write_bytes(license_file.read_bytes())
        (adapter/'README.md').write_text('# GameLab-1 experimental text QA adapter\n\nDeveloped by 914 Labs — https://914labs.dev/\n\nBase: '+config['model']+' at '+config['revision']+'. Base license: Apache-2.0.\n\nOne-epoch, language-only LoRA on private policy-assisted editorial QA briefs. Not qualified for production, visual defect detection or gameplay. See the accompanying measured job receipt.\n')
        state['adapter']=str(adapter);state['adapter_files']={str(f.relative_to(adapter)):sha(f) for f in adapter.rglob('*') if f.is_file()}
        del optimizer;torch.cuda.empty_cache();model.gradient_checkpointing_disable();model.eval()
        state['post_validation_loss']=loss_on('validation')
        state['post_validation']=evaluate('validation','post-validation')
        state['post_test']=evaluate('test','post-test')
        state['status']='trained_experimental_pending_independent_gameplay_and_visual_evaluation'
        state['production_qualified']=False;phase('complete')
    except BaseException as exc:
        state['status']='interrupted' if isinstance(exc,(KeyboardInterrupt,TimeoutError)) else 'failed'
        state['error']={'type':type(exc).__name__,'message':str(exc)[:1000]}
        traceback.print_exc();raise
    finally:
        state['finished_at']=datetime.datetime.now(datetime.timezone.utc).isoformat()
        state['process_peak_rss_bytes']=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024
        save()


if __name__=='__main__':main()

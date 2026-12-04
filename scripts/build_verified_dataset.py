"""Curate factual oracle examples from this project's real repeated runs only.

Does not approve historical claims, game art, third-party weights or raw sessions.
"""
import json
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from gamelab.curation import curate_dataset
from gamelab.domain import digest

roots=[Path('outputs/detector-benchmark/runs'),Path('outputs/game-benchmarks/runs')]
examples=[]
for root in roots:
    for report in root.glob('*/report.json'):
        run=json.loads(report.read_text())
        if run['status']!='completed' or any(a.get('harness_error') or a.get('agent_failures') for a in run['attempts']):continue
        by_name={}
        for attempt in run['attempts']:
            for check in attempt['checks']:by_name.setdefault(check['name'],[]).append(check)
        for name,checks in by_name.items():
            if len(checks)<2 or len({c['passed'] for c in checks})!=1:continue
            # Use generated structured test facts, never copy raw visual/game content into the text set.
            prompt={'assertion':name,'category':checks[0]['category'],'expected':checks[0]['expected'],
                    'actual':checks[0]['actual'] if isinstance(checks[0]['actual'],(int,float,bool)) else 'Assertion result captured in source report',
                    'passing_repetitions':sum(c['passed'] for c in checks),'repetitions':len(checks)}
            answer={'oracle_passed':checks[0]['passed'],'confirmed_assertion_failure':not checks[0]['passed'],
                    'root_cause':'not_established','game_quality':'not_inferred'}
            examples.append({'id':digest({'run':run['id'],'name':name}),'game':run['spec']['game'],
                'state':'verified','training_eligible':True,'rights':'commercial_approved',
                'rights_basis':'914 Labs generated structured test facts only; no game media or historical text',
                'reviewed_by':'repeated-executable-oracle-v1','human_reviewed':False,'evidence':[str(report.resolve())],
                'messages':[{'role':'user','content':json.dumps(prompt)},{'role':'assistant','content':json.dumps(answer)}]})
output=Path('training/datasets/gamelab-1-verified-oracles')
manifest=curate_dataset(examples,output)
manifest.update(scope='Small structured oracle-fact dataset, not multimodal gameplay training data',human_reviewed=False,
                source_runs=len({e['evidence'][0] for e in examples}),training_executed=False,sufficient_for_model_training=False)
(output/'manifest.json').write_text(json.dumps(manifest,indent=2))
print(json.dumps({k:v for k,v in manifest.items() if k!='rejected'},indent=2))

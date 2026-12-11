"""Build an offline owner-review worksheet without approving data or training."""
from __future__ import annotations
import base64,hashlib,html,json,re
from pathlib import Path

BOOTSTRAP_SRI='sha384-yEPZ7jP9S0QKiUQ0m3jjsO4ProIW7wvR9gXkI7JOGa2XVsw53Yke2bsdkBbjmmiX'
STYLE='''body{background:#f4f6fa;color:#172438}main{max-width:1100px}.brand{letter-spacing:.12em;font-weight:750}.topbar{background:#122238;color:white}.evidence-image{width:100%;max-height:360px;object-fit:contain;background:#172438;border-radius:.5rem}video{width:100%;max-height:340px;background:#172438}.case-card{border:1px solid #dce2ea;border-radius:.8rem}.case-id{font-size:.75rem;color:#56637a;overflow-wrap:anywhere}summary{cursor:pointer}pre{white-space:pre-wrap;font-size:.8rem}.review-controls{position:sticky;top:0;z-index:5;background:white;border-bottom:1px solid #dce2ea}.status{min-height:1.5rem}.badge{white-space:normal;text-align:left}footer a{color:inherit}@media(max-width:767px){.review-controls{position:static}}'''
SCRIPT=r'''
const data=JSON.parse(document.getElementById('packet-data').textContent);
const decisions=new Map();
const byId=id=>document.getElementById(id);
function make(tag,text,classes){const e=document.createElement(tag);if(text!==undefined)e.textContent=text;if(classes)e.className=classes;return e;}
function selection(label,options,onChange){const box=make('label',undefined,'form-label w-100');box.append(make('span',label,'d-block mb-1 fw-semibold'));const select=make('select',undefined,'form-select');for(const [value,text] of options){const o=make('option',text);o.value=value;select.append(o);}select.addEventListener('change',()=>onChange(select.value));box.append(select);return box;}
function update(){byId('progress').textContent=[...decisions.values()].filter(d=>d.label_decision!=='pending').length+' of '+data.cases.length+' decisions recorded in this worksheet';}
const friendly={reproduced_fix_pair:'Failed before, passed after',healthy_control:'Passed in both versions',inconclusive:'Evidence is inconclusive'};
for(const row of data.cases){
 const card=make('article',undefined,'case-card bg-white p-4 mb-3');card.dataset.game=row.game;card.dataset.search=(row.game+' '+row.title).toLowerCase();
 card.append(make('div',row.game,'small fw-semibold text-primary mb-2'));card.append(make('h3',row.title,'h5'));
 card.append(make('div',friendly[row.proposed_label]||row.proposed_label,'badge text-bg-light border mb-2'));card.append(make('p',row.scope,'small text-secondary mb-2'));
 if(row.provenance==='controlled_fix_reversion')card.append(make('p','Controlled fix reversion: this is not an original pre-fix release.','small text-warning-emphasis'));
 card.append(make('p','Human review pending · training remains disabled','small fw-semibold'));
 if(row.results)card.append(make('p','Recorded outcomes: before '+row.results.before.map(x=>x?'pass':'fail').join(', ')+'; after '+row.results.after.map(x=>x?'pass':'fail').join(', '),'small'));
 const details=make('details',undefined,'mb-3');details.append(make('summary','Open the underlying evidence ('+row.evidence_assets.length+' files)','fw-semibold small'));
 for(const asset of row.evidence_assets){const line=make('div',undefined,'small mt-2');const link=make('a',asset.name);link.href=asset.relative_path;link.target='_blank';link.rel='noopener';line.append(link,make('span',' · SHA-256 '+asset.sha256,'case-id d-block'));details.append(line);}card.append(details);
 const decision={case_id:row.id,label_decision:'pending',rights_decision:'pending',evidence_checked:false,notes:'',training_eligible:false};decisions.set(row.id,decision);
 const grid=make('div',undefined,'row g-3');const left=make('div',undefined,'col-md-6');const right=make('div',undefined,'col-md-6');
 left.append(selection('Does the evidence support this label?',[['pending','Not reviewed'],['supported','Supported by the evidence'],['correction_needed','Needs correction'],['insufficient','Not enough evidence'],['exclude','Exclude this case']],v=>{decision.label_decision=v;update();}));
 right.append(selection('Permission to use the source material',[['pending','Not reviewed'],['owner_confirmed','I own it or have permission'],['license_confirmed','I checked a suitable license'],['not_permitted','Not permitted']],v=>{decision.rights_decision=v;}));grid.append(left,right);card.append(grid);
 const check=make('label',undefined,'form-check my-2');const tick=make('input',undefined,'form-check-input');tick.type='checkbox';tick.addEventListener('change',()=>{decision.evidence_checked=tick.checked;});check.append(tick,make('span','I checked the underlying evidence, not just the machine proposal.','form-check-label'));card.append(check);
 const noteLabel=make('label',undefined,'form-label w-100');noteLabel.append(make('span','Notes or corrections','d-block mb-1'));const notes=make('textarea',undefined,'form-control');notes.rows=2;notes.addEventListener('input',()=>{decision.notes=notes.value;});noteLabel.append(notes);card.append(noteLabel,make('div',row.id,'case-id'));byId('cases').append(card);
}
for(const game of [...new Set(data.cases.map(c=>c.game))].sort()){const o=make('option',game);o.value=game;byId('game-filter').append(o);}
function filter(){const game=byId('game-filter').value;const query=byId('search').value.trim().toLowerCase();for(const card of byId('cases').children)card.hidden=!!(game&&card.dataset.game!==game)||!!(query&&!card.dataset.search.includes(query));}
byId('game-filter').addEventListener('change',filter);byId('search').addEventListener('input',filter);
for(const collection of data.media){
 const section=make('section',undefined,'bg-white rounded-3 border p-4 my-3');section.append(make('h3',collection.title,'h5'),make('p',collection.note,'text-secondary small'));const grid=make('div',undefined,'row g-3');
 for(const asset of collection.assets){const col=make('div',undefined,'col-md-6');col.append(make('h4',asset.label,'h6'));let element;if(asset.kind==='image'){element=make('img',undefined,'evidence-image');element.alt=asset.label;}else{element=make('video');element.controls=true;element.preload='none';}element.src=asset.relative_path;col.append(element,make('p','SHA-256 '+asset.sha256,'case-id mt-2'));grid.append(col);}section.append(grid);byId('media').append(section);
}
byId('export').addEventListener('click',()=>{
 const reviewer=byId('reviewer').value.trim();const rows=[...decisions.values()];const touched=rows.filter(r=>r.label_decision!=='pending');
 if(!reviewer){byId('status').textContent='Enter your name before exporting.';byId('reviewer').focus();return;}
 if(!touched.length){byId('status').textContent='Record at least one label decision first.';return;}
 if(touched.some(r=>r.label_decision==='supported'&&!r.evidence_checked)){byId('status').textContent='Confirm that you checked the evidence for each supported label.';return;}
 const worksheet={schema:'914-gamelab-owner-review-worksheet-v1',created_utc:new Date().toISOString(),reviewer_self_assertion:reviewer,review_packet_sha256:data.review_packet_sha256,decisions:rows,training_eligible:false,note:'Owner worksheet only. Sealed source cases and training gates have not been changed.'};
 const blob=new Blob([JSON.stringify(worksheet,null,2)+'\n'],{type:'application/json'});const url=URL.createObjectURL(blob);const link=make('a');link.href=url;link.download='914-gamelab-review-'+new Date().toISOString().replaceAll(':','-')+'.json';document.body.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);byId('status').textContent='Review worksheet exported. Original evidence and training permissions are unchanged.';
});update();
'''

def build_packet(cases:list[dict],output:Path,bootstrap_css:Path,media:list[dict]|None=None):
    ids=[r['id'] for r in cases]
    if not cases or len(ids)!=len(set(ids)) or any(not re.fullmatch('[A-Za-z0-9_-]{1,80}',s) for s in ids):raise ValueError('Unique stable case IDs required')
    css=bootstrap_css.read_bytes()
    if 'sha384-'+base64.b64encode(hashlib.sha384(css).digest()).decode()!=BOOTSTRAP_SRI:raise ValueError('Bootstrap CSS does not match the reviewed stable release')
    rows=[{k:r.get(k) for k in ['id','game','title','proposed_label','scope','results','provenance']}|{'human_reviewed':False,'training_eligible':False} for r in cases]
    sources=[];collections=[];evidence_by_hash={}
    for original,row in zip(cases,rows):
        row['evidence_assets']=[]
        for evidence in original.get('evidence',[]):
            source=Path(evidence['path'])
            # Reports/logs only; executable source and builds remain outside the worksheet.
            if source.suffix.lower() not in {'.json','.log','.txt'}:continue
            if source.is_symlink() or source.stat().st_size>25_000_000:raise ValueError('Unsupported evidence report')
            raw=source.read_bytes();sha=hashlib.sha256(raw).hexdigest()
            if sha!=evidence['sha256'] or len(raw)!=evidence['bytes']:raise ValueError('Evidence report checksum changed')
            if sha not in evidence_by_hash:
                relative='assets/evidence-'+sha+('.json' if source.suffix.lower()=='.json' else '.txt')
                evidence_by_hash[sha]=relative;sources.append((relative,raw))
            row['evidence_assets'].append({'name':source.name,'relative_path':evidence_by_hash[sha],'sha256':sha})
    for i,collection in enumerate(media or []):
        assets=[]
        for j,asset in enumerate(collection['assets']):
            p=Path(asset['path']);extension=p.suffix.lower()
            if p.is_symlink() or extension not in {'.png','.jpg','.jpeg','.mp4','.webm'} or p.stat().st_size>100_000_000:raise ValueError('Unsupported private media asset')
            raw=p.read_bytes()
            if hashlib.sha256(raw).hexdigest()!=asset['sha256']:raise ValueError('Media checksum changed')
            relative=f'assets/media-{i}-{j}{extension}';sources.append((relative,raw));assets.append({'label':asset['label'],'relative_path':relative,'sha256':asset['sha256'],'kind':'image' if extension in {'.png','.jpg','.jpeg'} else 'video'})
        collections.append({'title':collection['title'],'note':collection['note'],'assets':assets})
    digest=hashlib.sha256(json.dumps({'cases':rows,'media':collections},sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    payload={'cases':rows,'review_packet_sha256':digest,'media':collections}
    data=json.dumps(payload,ensure_ascii=False).replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026')
    style=css.decode()+'\n'+STYLE
    script_hash=base64.b64encode(hashlib.sha256(SCRIPT.encode()).digest()).decode();style_hash=base64.b64encode(hashlib.sha256(style.encode()).digest()).decode()
    csp=f"default-src 'none'; img-src 'self' data: file:; media-src 'self' file:; style-src 'sha256-{style_hash}'; script-src 'sha256-{script_hash}'; base-uri 'none'; form-action 'none'"
    page=f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="{html.escape(csp,quote=True)}"><title>914 Labs · Review game evidence</title><style>{style}</style></head><body>
<div class="topbar py-3"><div class="container brand">914 LABS · GAMELAB</div></div>
<header class="container py-4"><h1 class="display-6 fw-semibold">Review the evidence</h1><p class="lead">Check the requirement, evidence and permitted use. Export your decisions as a private worksheet.</p><p class="mb-0">{len(rows)} comparison cases · source evidence is unchanged · training remains disabled</p><p class="small">Export before closing or refreshing: decisions are held only in this tab. Evidence links open local reports in another tab.</p></header>
<div class="review-controls py-3"><div class="container"><div class="row g-2"><div class="col-md-4"><label class="form-label small" for="reviewer">Your name</label><input class="form-control" id="reviewer" autocomplete="name" placeholder="Enter your name"></div><div class="col-md-5 d-flex align-items-end"><button class="btn btn-primary w-100" id="export">Export my review decisions</button></div><div class="col-md-3 d-flex align-items-end"><span class="small" id="progress"></span></div></div><p class="status small mt-2 mb-0" id="status" role="status"></p></div></div>
<main class="container py-4"><div class="alert alert-info">This worksheet does not approve training or modify the sealed dataset. Check the underlying evidence before supporting a label.</div><h2 class="h4">Recorded visual evidence</h2><div id="media"></div><h2 class="h4 mt-4">Case decisions</h2><div class="row g-2 mb-3"><div class="col-md-5"><label class="form-label" for="game-filter">Game</label><select class="form-select" id="game-filter"><option value="">All games</option></select></div><div class="col-md-7"><label class="form-label" for="search">Find a case</label><input class="form-control" id="search" placeholder="Search requirements"></div></div><div id="cases"></div></main>
<footer class="container pb-4 small text-secondary">Private offline review worksheet. Developed by <a href="https://914labs.dev/" rel="noreferrer">914 Labs</a>.</footer>
<script type="application/json" id="packet-data">{data}</script><script>{SCRIPT}</script></body></html>'''
    output.mkdir(parents=True,exist_ok=False);(output/'assets').mkdir()
    for relative,raw in sources:(output/relative).write_bytes(raw)
    (output/'index.html').write_text(page,encoding='utf-8')
    receipt={'cases':len(rows),'review_packet_sha256':digest,'bootstrap_version':'5.3.9','hash_scope':'Selected review fields and checked evidence/media attachments; not original JSONL bytes','media_assets':sum(len(c['assets']) for c in collections),'evidence_reports':len(evidence_by_hash),'human_approved':0,'training_eligible':0,'source_cases_modified':False,'output_sha256':hashlib.sha256(page.encode()).hexdigest(),'scope':'Offline self-attested review worksheet, not authentication or a training approval backend.'}
    (output/'packet-receipt.json').write_text(json.dumps(receipt,indent=2)+'\n');return receipt

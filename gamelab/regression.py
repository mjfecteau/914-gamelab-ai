"""Change-based regression selection with a conservative smoke-test floor."""
import hashlib
import hmac

SYSTEMS={
    'chess_rules':['chess','legal','checkmate','movegenerator'],
    'scoring':['score','reward','delivery','fare'],
    'controls':['input','control','touch','keyboard'],
    'rendering':['shader','render','material','animation','knight','mounted'],
    'ui':['interface','menu','style','css','html','ui'],
    'progression':['mission','level','turn','progression','timer','clock'],
    'persistence':['save','storage','migration','database'],
}


def select_regressions(paths):
    selected={'browser_smoke','uncaught_exceptions'}
    matched={}
    for system,terms in SYSTEMS.items():
        hits=[path for path in paths if any(term in path.casefold() for term in terms)]
        if hits:
            matched[system]=hits;selected.add(system)
    return {'selected':sorted(selected),'matched_paths':matched,'coverage':'heuristic selection; does not prove changed-system coverage'}


def verify_github_signature(body: bytes,signature: str,secret: str):
    if not secret or not signature.startswith('sha256='):
        return False
    expected='sha256='+hmac.new(secret.encode(),body,hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected,signature)

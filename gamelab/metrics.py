"""Measured proxies, never proof of entertainment or human frustration."""
import math
from collections import Counter


def gameplay_metrics(attempts):
    actions=[a for attempt in attempts for a in attempt.get('actions',[]) if a.get('phase')!='setup']
    counts=Counter((a['action']['kind'],a['action'].get('key'),a['action'].get('selector')) for a in actions)
    total=sum(counts.values())
    entropy=-sum((n/total)*math.log2(n/total) for n in counts.values()) if total else None
    states=[s for attempt in attempts for s in attempt.get('state_hashes',[])]
    failures=sum(len(a.get('agent_failures',[])) for a in attempts)
    return {'time_to_first_recorded_input_seconds':min((a['at_seconds'] for a in actions),default=None),
            'executed_gameplay_actions':total,'action_entropy_bits':entropy,
            'dom_state_unique_fraction':len(set(states))/len(states) if states else None,
            'agent_action_failures':failures,'mission_completion_rate':None,'human_frustration':None,
            'entertainment_prediction':None,'human_calibration':'not_available',
            'limitations':'DOM state diversity cannot measure canvas gameplay variety. Input time is not time to a human-meaningful interaction. Entropy is a proxy, not fun.'}

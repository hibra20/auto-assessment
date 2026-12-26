"""Flow estimate: one worst study time per topology, and further ones for what does not converge there.

No PowerFactory here: which study times to calculate, from what the estimate ranked and what the sweeps report.
"""

from __future__ import annotations

# Study times a contingency that does not converge is calculated at, the worst one included.
N1_WORST_TIME_ATTEMPTS = 3


class Selection(dict):
    """{study time: contingencies to calculate in AC}; `groups` = what the estimate ranked, per side and topology.

    A group: 'side', its 'moments', 'ranking' (those with a flow result, the worst first), 'chosen' (the study times
    the estimate selected) and, after calculate_further, 'fallback' = {study time: contingencies carried there}.
    """

    def __init__(self, chosen, groups):
        super().__init__(chosen)
        self.groups = groups


def calculate_further(selection, failed, run, attempts=N1_WORST_TIME_ATTEMPTS):
    """Calculate what did not converge at the worst study time of its topology at the next-worst one.

    `failed` = {study time: contingencies without convergence} of what `selection` asked for. `run({study time:
    contingencies})` calculates these on every side and returns that mapping for them. A contingency is tried at
    `attempts` study times of a topology at most; one calculated there already is not calculated again.
    """
    calculated = {moment: set(keys) for moment, keys in selection.items()}
    failed = {moment: set(keys) for moment, keys in failed.items()}
    walks = []
    for group in selection.groups:
        group['fallback'] = {}
        worst = group['ranking'][:1]
        if worst and group['chosen'] == worst:      # without a flow result every study time is calculated anyway
            walks.append((group, worst[0], set(calculated.get(worst[0], ()))))
    for attempt in range(1, attempts):
        wanted, onward = {}, []
        for group, moment, asked in walks:
            bad = asked & failed.get(moment, set())
            if not bad or attempt >= len(group['ranking']):
                continue
            following = group['ranking'][attempt]
            group['fallback'][following] = len(bad)
            onward.append((group, following, bad))
            missing = bad - calculated.get(following, set())
            if missing:
                wanted.setdefault(following, set()).update(missing)
        if wanted:
            for moment, keys in run(wanted).items():
                failed.setdefault(moment, set()).update(keys)
            for moment, keys in wanted.items():
                calculated.setdefault(moment, set()).update(keys)
        walks = onward

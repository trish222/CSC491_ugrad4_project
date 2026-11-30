"""NASA93 oracle source appended to the pinned Python ezr module."""
from statistics import median


def nasa_oracle(calibration: TBL) -> ORACLE:
    """Build a labeller from complete training projects only.

    Pass a table built from training IDs only. The returned labeller
    accepts a row with masked goals and returns a labelled copy.
    """
    goals = [col.at for col in calibration.y]
    projects = [row for row in calibration.rows
                if all(row[at] != "?" for at in goals)]
    if not goals or not projects:
        raise ValueError("The NASA oracle needs training projects with recorded goals.")

    def label(proposal: ROW) -> ROW:
        if all(proposal[at] != "?" for at in goals):
            return proposal
        neighbors = sorted(projects, key=lambda row: xdist(calibration, proposal, row))[:5]
        labelled = proposal.copy()
        for at in goals:
            if labelled[at] == "?":
                labelled[at] = median(row[at] for row in neighbors)
        return labelled

    return label

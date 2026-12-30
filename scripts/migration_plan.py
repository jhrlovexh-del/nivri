"""Derive an offline migration test plan without importing historical code."""

import json
import re
import tomllib
from itertools import groupby

from scripts.inspect_relations import git, revisions


def plan(rows, approved):
    """Check every contiguous release interval, keeping all reviewed snapshots."""
    positions = {sha: i for i, (sha, _) in enumerate(rows)}
    if not rows or len(positions) != len(rows) or len(rows) > 2048:
        raise ValueError("Incomplete or ambiguous history")
    if not approved or not set(approved) <= positions.keys() or len(set(approved)) != len(approved):
        raise ValueError("Unknown or duplicate approval")
    if sorted(approved, key=positions.get) != approved or approved[0] != rows[0][0]:
        raise ValueError("Check the first revision and order")
    selected = set(approved)
    cases = []
    missing = []
    for version, group in groupby(rows, key=lambda r: r[1]):
        block = [sha for sha, _ in group]
        if not re.fullmatch(r"[0-9]+(?:\.[0-9]+){2}", version):
            raise ValueError("Unrecognized release")
        hits = [sha for sha in block if sha in selected]
        cases.extend(hits)
        if not hits and block[-1] != rows[-1][0]:
            missing.append(dict(version=version, first=block[0], proposed=block[-1]))
    return dict(cases=cases, missing=missing)


def versions(ids):
    # Read committed package metadata in one batch. No checkout or execution.
    raw = git("cat-file", "--batch", stdin="".join(f"{sha}:pyproject.toml\n" for sha in ids))[0]
    parts = re.split(r"(?m)^[0-9a-f]{40} blob [0-9]+\n", raw)
    if parts[0] or len(parts) != len(ids) + 1:
        raise ValueError("Missing package metadata")
    return [tomllib.loads(part)["project"]["version"] for part in parts[1:]]


ARCHIVE_TIP = "66f0b6de833f23c2c5056deff37afb7e666ad420"
TEAM_BASE = "08af1231b74ebbe6ede4de0d98ae1b7decd113ff"
WORKFLOW_BASE = "03fd74b835dbd3ea2b06d123071d70ba5ac45b8e"
HANDOFF_BASE = "e4170b0ee3dd6e703557a2766f28daf1ad55c98c"
MEMORY_BASE = "da189df7aa056005a496b0a0dd3483748d9fc17d"
MISSION_BASE = "eddef93b7537fd1ea42a9be9f66db31d59720b43"
SUBSCRIPTIONS_BASE = "1bc1d70a192ccb165e4e44e1fce25487e93d5259"
EXPERIMENT_BASE = "e914dee78b824bc3a417787a6d47546d6a3fa501"
TABLE_BASE = "bd96411550c2fd203f3567e556de3c3c40ecb506"
LEARNING_BASE = "e71c12661f331d22d9945aac3c9ad7d83770af84"
EVIDENCE_BASE = "3984633bf4ac1c7b6cc201644f0bd742059f3930"
PRACTICE_BASE = "2209efe7728a24a0088ca9a608d7ec124e9d4c1b"
PAIRED_BASE = "6631f2857d9ab4f3c0ebb210482567f8ed28065a"
SYNTHESIS_BASE = "730afc2cf3e88a5acbd29158928db48735b61220"
SELECTION_BASE = "d8e37fe90ccda35d1270b34c35cbec289eac1f01"
ROUTING_BASE = "26d7c139970f9611311cc2f0ddcabf25fcd684cb"
ENTRY_BASE = "6a6dcabb48c0144bc0acadbd1128390556cd4b02"
BRIEF_BASE = "d7038f88ca630804efb28179cd347bec61cc9631"
EDITOR_BASE = "82580263aead3f7422cb3505ba4ce1a8f4e67176"
PORTABLE_BASE = "8afdd6ef781ac9eca6156cbfdadbd1210d1587cb"
DIAGNOSIS_BASE = "184ac1c02d2dbdae69bc6f4428253e496e84a291"
CORRECTIONS_BASE = "2b9ddd4e573d92227e7cf559030c3fe3e7eab7f2"
BRIEFING_BASE = "cb235a0e6c534da1a81cfa3181974113be12d476"
MANIFESTS_BASE = "31caa07a8b6d54640eeb87fdadb50e4950d90122"
COMPLETE_BASE = "2d8834059b92aac7263d4d64841f2457849f128e"
STRATEGY_BASE = "b616097162939478193e863eb2491fcca53077f7"
RECEIPT_BASE = "412de1a41a83182443aeba69cf0dc28a44f93b94"
RECALL_BASE = "bb78830089baca94898f3daf0875f8d7e789a15b"
CONDITIONS_BASE = "28571a4cced8a1a2617649d54840419cf3387aad"
PAIRING_BASE = "33ff8235cee48300379e2defea50d1cd5c1361b4"
RULING_BASE = "95615187d508bbcb9f64e3872048d5051c685799"
SCOPE_BASE = "ba188a2f3f649a836a86eb8d31fc87c9032f5e61"
CONSTRAINTS_BASE = "17d936164de5dbc74bb70cb03cdfcdde54aedd01"
LIBRARY_BASE = "9c3af2d082f11417754104813f5b7d1ba3b487cc"
SWITCH_BASE = "2307f796af2babff777122664c2ac7d79fd8e4bd"
WITNESS_BASE = "0bf1b857c2dde5a2d626764ac0bdb9e0779ab7de"
COUNTERCHECK_BASE = "f175a4d8648011104a4c126b39d58a70775fb314"
REMEDIES_BASE = "aeb24dadea9bedd6ee2231ad91ed806a48b4082d"
GROUP_TOOLS_BASE = "d2581e02104f30bd480524fcdaf4f2418a55a4db"
PURPOSE_BASE = "3561526f90225e1c50e34b95be9ce4e118ff0075"
GROUP_TEAM_BASE = "46b3579b0b6034ea11dc952804ffb208f1abf1d9"
CALCULATED_FIRST_BASE = "1191589f2a1f97cd64008f16a5b91625afbac55b"
CALCULATED_BASE = "5161420fe94fd6d1b091caaba76d257e5f9669ae"
TRIALS_BASE = "3f08f026c6ef5d4101414a8395eb2a06ca663bf3"
REUSE_BASE = "1f311927c92f35c4d826244eb675a0dd89112eb2"
TRANSFER_BASE = "2d2736d729eb871d82b64ecca5856766d00a110a"
CONTRAST_BASE = "0cb5ad9ede6b365ca2807ea6e42094c0fa7f6eec"
DISCOVERY_BASE = "c5cc75eab28d381304ff16a4cc59252ca94ae046"
ACCOUNTS_BASE = "198714dd6d1318c1903059cb5d9ba63cc8188cb9"
PUBLIC_RELEASE_BASE = "a0dc5463d958f4b45c4ff49e770eea4a5055a30f"
PUBLIC_BASE = "74718e9db55fc24d65b11b4cbd194bc996d86df8"
DESKTOP_BASE = "90b4c47376a77dca96a696338d126bdeaef4a037"
WORKBENCH_BASE = "994b70931eab4d1f0439d957d32f616e838f208c"
PARALLEL_BASE = "58ef9f422c13a515615055c189b5fb0384a4f940"
OFFLINE_BASE = "a06ee04b00f3d1d15763d03618915e5f0ffacc00"
REVIEWED_BASE = "5d3878bcaf1ade427fb8c3ec0d406a2ae410b1a9"

EXTRA = (
    "d904306c9534686b86d1f2189bb79e840f461156",
    "afceaa698efa15298fbb0a411b41c983d3f8256b",
    "0e9a61148c034b7b426a0f48eb5f967ddfe617f0",
    "7d320737501be4536b449f2eff3b3c4474f49e37",
    "72f29bcc9c66480904ae0ff86a66bc06824cb026",
    "5a13f95a0283d22e95b80974ba5d89199a0d3943",
    "7e09559de345571deb53f380939374e717cdee55",
    "359df06d798d962f2209259eee305dfcefd89b2f",
    "46d7c2493593b210989ad492e2b3d76fd6e3fd65",
    "685d17558f0a6f32781c126b64567e8937855a56",
    "7b5afca8d46dbc2eeb2427249e1f451748663a62",
    "c302c7ac5e402d76c5f88fefb589c63f26fbffd4",
    "3b3dc44212413dd61020171af3059c9fc0d554a9",
    "083ab0a7a281a9036835f95e3ba8dce6ff06079c",
    "e1f53c909eeba2248e6ba20d48ee01436f28e4f3",
    "16bdb98123bfdc28bfb2ddb06ad165b67062f0eb",
    "2ab2651ce9feaceb76bbdac1547796a831b0ae44",
    "f5ff338da903eb9816f1d1da18d7e3bd6efbe13d",
    "3949bb643bb3feda5efe5b401f00573ede5a59e8",
    "832d63ff4ce3518246d5445dfd652512e7618209",
    ARCHIVE_TIP,
    TEAM_BASE,
    WORKFLOW_BASE,
    HANDOFF_BASE,
    MEMORY_BASE,
    MISSION_BASE,
    SUBSCRIPTIONS_BASE,
    EXPERIMENT_BASE,
    TABLE_BASE,
    LEARNING_BASE,
    EVIDENCE_BASE,
    PRACTICE_BASE,
    PAIRED_BASE,
    SYNTHESIS_BASE,
    SELECTION_BASE,
    ROUTING_BASE,
    ENTRY_BASE,
    BRIEF_BASE,
    EDITOR_BASE,
    PORTABLE_BASE,
    DIAGNOSIS_BASE,
    CORRECTIONS_BASE,
    BRIEFING_BASE,
    MANIFESTS_BASE,
    COMPLETE_BASE,
    STRATEGY_BASE,
    RECEIPT_BASE,
    RECALL_BASE,
    CONDITIONS_BASE,
    PAIRING_BASE,
    RULING_BASE,
    SCOPE_BASE,
    CONSTRAINTS_BASE,
    LIBRARY_BASE,
    SWITCH_BASE,
    WITNESS_BASE,
    COUNTERCHECK_BASE,
    REMEDIES_BASE,
    GROUP_TOOLS_BASE,
    PURPOSE_BASE,
    GROUP_TEAM_BASE,
    CALCULATED_FIRST_BASE,
    CALCULATED_BASE,
    TRIALS_BASE,
    REUSE_BASE,
    TRANSFER_BASE,
    CONTRAST_BASE,
    DISCOVERY_BASE,
    ACCOUNTS_BASE,
    PUBLIC_RELEASE_BASE,
    PUBLIC_BASE,
    DESKTOP_BASE,
    WORKBENCH_BASE,
    PARALLEL_BASE,
    OFFLINE_BASE,
    REVIEWED_BASE,
)


def challenge(rows, approved):
    """Omit each reviewed snapshot once. Other pins for that release are controls."""
    result = plan(rows, approved)
    if result["missing"]:
        return result
    labels = dict(rows)
    trials = []
    for omitted in approved[1:]:
        remaining = [sha for sha in approved if sha != omitted]
        gaps = plan(rows, remaining)["missing"]
        trials.append(dict(omitted=omitted, version=labels[omitted], gaps=gaps))
    return dict(**result, trials=trials)


def first_parent_history(start, tip):
    chain = git("rev-list", "--first-parent", "--max-count=2049", tip)[0].splitlines()
    if start not in chain or chain.index(start) >= 2048:
        raise ValueError("Full migration history required, including the 0.109 archive")
    return chain[: chain.index(start) + 1][::-1]


def release_path(root, head):
    """A consolidated release shares main with the frozen 0.109 integration branch."""
    current = first_parent_history(root, head)
    if ARCHIVE_TIP in current:
        return current
    archive = first_parent_history(root, ARCHIVE_TIP)
    if set(archive).intersection(current) != {root}:
        raise ValueError("Unexpected split inside the reviewed archive")
    return archive + current[1:]


def include_reviewed_fix(chain):
    """Keep the pinned 0.149 runtime fix, a sibling of the original 0.150 trial."""
    if TRIALS_BASE not in chain:
        return chain
    # Do not walk arbitrary merged branches. Both reviewed commits must have
    # the same single parent and the exact release merge must join them.
    index = chain.index(TRIALS_BASE)
    if index < 2 or CALCULATED_BASE in chain:
        raise ValueError("Unexpected trial history")
    parent, trial = chain[index - 2 : index]
    for commit, expected in (
        (TRIALS_BASE, [trial, CALCULATED_BASE]),
        (trial, [parent]),
        (CALCULATED_BASE, [parent]),
    ):
        lineage = git("rev-list", "--parents", "-1", commit)[0].split()
        if lineage != [commit, *expected]:
            raise ValueError("Unexpected trial history")
    return [*chain[: index - 1], CALCULATED_BASE, *chain[index - 1 :]]


def discover(extra=EXTRA):
    *approved, head = revisions()
    chain = include_reviewed_fix(release_path(approved[0], head))
    positions = {sha: i for i, sha in enumerate(chain)}
    unknown = set(approved).union(extra).difference(positions)
    if unknown:
        raise ValueError(f"Missing approved migration revisions: {sorted(unknown)}")
    ordered = sorted([*approved, *extra], key=positions.__getitem__)
    if [sha for sha in ordered if sha in approved] != approved:
        raise ValueError("Integration order changed")
    return challenge(list(zip(chain, versions(chain), strict=True)), ordered)


if __name__ == "__main__":
    print(json.dumps(discover(), indent=2))

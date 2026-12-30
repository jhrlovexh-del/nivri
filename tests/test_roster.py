"""Read-only status can establish a directory match, never a grant to send."""

import pytest

from scripts.inspect_roster import inspect


def item():
    return dict(name="sample", agent="grok", id="sample-1")


def reader(data, *, online=True, account=None):
    def get(command):
        if command == ("orca", "status"):
            return dict(app=dict(running=online), runtime=dict(reachable=online))
        assert online
        if command == ("orca", "bot", "list"):
            return dict(bots=data)
        assert command == ("grok", "usage")
        if account is None:
            raise TimeoutError
        return account

    return get


@pytest.mark.parametrize(
    "value,risk",
    [
        (None, "unknown"),
        ({}, "unknown"),
        (dict(payAsYouGo={}), "unknown"),
        (dict(payAsYouGo=dict(mode="off")), "unknown"),
        (dict(payAsYouGo=dict(mode="unlimited")), "unlimited"),
    ],
)
def test_usage_does_not_grant_delivery(value, risk):
    row = dict(item(), paused=False, chats=["unrelated"])
    report = inspect([item()], read=reader([row], account=value), usage=True)
    assert report["members"] == [dict(position=1, identity="match")]
    assert report["grok_usage"] == risk and report["sent"] == 0
    assert not report["delivery_authorized"] and not report["extra_cost_verified"]
    assert "sample" not in str(report) and "unrelated" not in str(report)


def test_wrong_target_and_offline_never_launch_or_return_chats():
    row = dict(item(), paused=False)
    for bots in [
        [dict(row, paused=True)],
        [dict(row, agent="other")],
        [row, dict(row, id="sample-2")],
        [],
        [dict(row, id="sample-2")],
    ]:
        assert inspect([item()], read=reader(bots))["members"][0]["identity"] != "match"
    assert (
        inspect([item()], read=reader([], online=False), usage=True)["members"][0]["identity"]
        == "offline"
    )
    with pytest.raises(ValueError):
        inspect([item(), item()], read=reader([row]))
    with pytest.raises(ValueError):
        inspect([dict(item(), chats=[])], read=reader([row]))

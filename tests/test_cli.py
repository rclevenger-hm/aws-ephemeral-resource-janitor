import json
import sys
from unittest.mock import Mock

import pytest

from janitor import __main__ as cli


@pytest.fixture
def entry(monkeypatch):
    policy = Mock()
    aws = Mock()
    aws.store.return_value.get.return_value = {"status": "complete"}
    aws.store.return_value.plans.return_value = []
    load = Mock(return_value=policy)
    factory = Mock(return_value=aws)
    run = Mock(return_value={"status": "complete"})
    monkeypatch.setattr(cli, "load_policy", load)
    monkeypatch.setattr(cli, "AWS", factory)
    monkeypatch.setattr(cli, "run", run)

    def invoke(*args):
        monkeypatch.setattr(sys, "argv", ["aws-janitor", *args])
        return cli.main()

    return invoke, load, factory, aws, run


@pytest.mark.parametrize(
    "args",
    [
        ("--run-id", ""),
        ("--run-id", "  "),
        ("--run-id", "valid", "--dry-run"),
        ("--run-id", "valid", "--resource-id", "resource"),
        ("--run-id", "valid", "--instance-id", "instance"),
    ],
)
def test_invalid_lookup_stops_before_aws(entry, args):
    invoke, load, factory, aws, run = entry
    with pytest.raises(SystemExit) as exc:
        invoke(*args)
    assert exc.value.code == 2
    load.assert_not_called()
    factory.assert_not_called()
    aws.verify_account.assert_not_called()
    run.assert_not_called()


def test_valid_lookup_is_read_only(entry, capsys):
    invoke, _, _, aws, run = entry
    store = aws.store.return_value
    store.get.return_value = {"status": "complete"}
    store.plans.return_value = [{"decision": "skip"}]
    assert invoke("--run-id", "valid") == 0
    aws.verify_account.assert_called_once_with()
    store.get.assert_called_once_with("run#valid")
    store.plans.assert_called_once_with("valid")
    assert json.loads(capsys.readouterr().out) == {
        "summary": {"status": "complete"},
        "resources": [{"decision": "skip"}],
    }
    run.assert_not_called()


def test_missing_report_never_falls_through(entry):
    invoke, _, _, aws, run = entry
    aws.store.return_value.get.return_value = None
    with pytest.raises(SystemExit) as exc:
        invoke("--run-id", "missing")
    assert exc.value.code == 2
    run.assert_not_called()


def test_dry_run_with_resource_filter_is_still_supported(entry):
    invoke, load, _, aws, run = entry
    assert invoke("--dry-run", "--resource-id", "resource") == 0
    run.assert_called_once_with(
        load.return_value,
        {"dry_run": True, "resource_ids": ["resource"]},
        aws,
        aws.store.return_value,
    )

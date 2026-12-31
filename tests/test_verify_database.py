import json
import os
import subprocess
from pathlib import Path

import pytest


@pytest.mark.parametrize(
    "environment,healthy,fail,expected",
    [
        ("dev", True, False, True),
        ("prod", True, False, True),
        ("prod", True, True, False),
        ("prod", False, False, False),
    ],
)
def test_database_verification(tmp_path, monkeypatch,
                               environment, healthy, fail, expected):
    group = {
        "AutoScalingGroups": [{
            "DesiredCapacity": 2,
            "Instances": [
                {
                    "InstanceId": f"i-00{i}",
                    "LifecycleState": "InService",
                    "HealthStatus": "Healthy" if healthy else "Unhealthy",
                }
                for i in (1, 2)
            ],
        }]
    }

    mock_aws = tmp_path / "aws"
    mock_aws.write_text(r'''#!/usr/bin/env bash
echo "$*" >> "$MOCK_LOG"
case "$1 $2" in
  "autoscaling describe-auto-scaling-groups")
    echo "$MOCK_GROUP" ;;
  "ssm send-command")
    echo "mock-command" ;;
  "ssm wait")
    if [[ "$MOCK_FAIL" == yes && "${@: -1}" == i-002 ]]; then
      exit 1
    fi ;;
  *) exit 1 ;;
esac
''')
    mock_aws.chmod(0o755)

    log = tmp_path / "calls.log"
    monkeypatch.setenv("PATH", str(tmp_path) + ":" + os.environ["PATH"])
    monkeypatch.setenv("MOCK_GROUP", json.dumps(group))
    monkeypatch.setenv("MOCK_LOG", str(log))
    monkeypatch.setenv("MOCK_FAIL", "yes" if fail else "no")

    script = Path(__file__).resolve().parents[1] / "scripts/verify-database.sh"
    result = subprocess.run(
        ["bash", str(script), "test-asg", environment],
        capture_output=True, text=True
    )

    assert (result.returncode == 0) == expected

    calls = log.read_text()
    if healthy:
        assert f"CloudPulse-VerifyDatabase-{environment}" in calls
        assert calls.count("ssm wait") == 2
    else:
        assert "ssm send-command" not in calls

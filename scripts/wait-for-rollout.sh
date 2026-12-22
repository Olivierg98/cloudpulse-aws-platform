#!/usr/bin/env bash
set -euo pipefail

asg_name="${1:?Auto Scaling Group name required}"

for attempt in {1..60}; do
  status=$(aws autoscaling describe-instance-refreshes \
    --auto-scaling-group-name "$asg_name" \
    --query 'sort_by(InstanceRefreshes,&StartTime)[-1].Status' \
    --output text)

  echo "Attempt $attempt: Refresh status: $status"

  case "$status" in
    Failed|Cancelled|RollbackFailed|RollbackSuccessful)
      echo "Rollout failed or was rolled back"
      exit 1
      ;;
    Successful|None)
      group=$(aws autoscaling describe-auto-scaling-groups \
        --auto-scaling-group-names "$asg_name" \
        --output json)

      if jq -e '
        .AutoScalingGroups[0] |
        .LaunchTemplate as $template |
        .DesiredCapacity > 0 and
        (.Instances | length) == .DesiredCapacity and
        all(.Instances[];
          .LifecycleState == "InService" and
          .HealthStatus == "Healthy" and
          .LaunchTemplate.LaunchTemplateId == $template.LaunchTemplateId and
          .LaunchTemplate.Version == $template.Version)
      ' <<< "$group" > /dev/null; then
        echo "Rollout verified successfully"
        exit 0
      fi
      ;;
  esac

  sleep 20
done

echo "Timed out waiting for rollout"
exit 1

#!/usr/bin/env bash
set -euo pipefail

asg_name="${1:?Auto Scaling Group required}"
environment="${2:?Environment required}"

case "$environment" in
  dev|prod) ;;
  *) echo "Invalid environment"; exit 1 ;;
esac

group=$(aws autoscaling describe-auto-scaling-groups \
  --auto-scaling-group-names "$asg_name" \
  --output json)

ids=$(jq -er '
  .AutoScalingGroups |
  select(length == 1) |
  .[0] |
  select(.DesiredCapacity > 0 and
    (.Instances | length) == .DesiredCapacity and
    all(.Instances[];
      .LifecycleState == "InService" and
      .HealthStatus == "Healthy")) |
  .Instances[].InstanceId
' <<< "$group")

mapfile -t instance_ids <<< "$ids"

command_id=$(aws ssm send-command \
  --document-name "CloudPulse-VerifyDatabase-$environment" \
  --instance-ids "${instance_ids[@]}" \
  --timeout-seconds 60 \
  --query 'Command.CommandId' \
  --output text)

for instance_id in "${instance_ids[@]}"; do
  aws ssm wait command-executed \
    --command-id "$command_id" \
    --instance-id "$instance_id"
done

echo "Private database verification passed on all targeted instances"

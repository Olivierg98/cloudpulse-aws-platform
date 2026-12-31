# Deployment guide

CloudPulse uses GitHub Actions OIDC with temporary AWS credentials.

## One-time setup

Follow DEPLOYMENT-GOVERNANCE.md for:

- Terraform remote state and secure saved-plan storage.
- Separate planning and deployment IAM roles.
- GitHub environment restrictions and production approval.
- Reviewed initial ECR provisioning.
- Private SSM database verification prerequisites.

## Release flow

Trigger the Deploy AWS workflow manually from main.

The workflow builds an immutable application image,
generates a saved Terraform plan, obtains required approval,
applies the approved plan and verifies the rolling deployment.

Public smoke tests verify application health, image version
and restricted database access. Private SSM checks verify
database status on every targeted instance.

## Rollback

Identify the previous healthy image digest in ECR.
Generate and review a fresh recovery plan using that digest.
Apply only after approval and repeat all deployment checks.

## Teardown

Review destruction plans before applying them.
Production enables database deletion protection and requires
a final snapshot. Preserve the Terraform state bucket until
the infrastructure it manages has been removed.

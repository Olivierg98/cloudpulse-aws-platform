# CloudPulse — finding #4: deployment governance

Status: candidate implementation for offline review. No AWS deployment or GitHub settings changes were executed while preparing these files. The workflow is based on the configuration Olivier pasted in chat, not a fresh checkout of the repository.

## 1. Install locally now (no AWS)

In VS Code, close unsaved deployment editor tabs or save your current work first. Open the downloaded deploy.yml and use Ctrl+A then Ctrl+C. Open the existing repository file .github/workflows/deploy.yml, Ctrl+A, Ctrl+V, Ctrl+S. Replace the whole file rather than append. Open a new file infra/bootstrap/plan-storage.tf and paste the entire downloaded plan-storage.tf; save. Add this guide as docs/DEPLOYMENT-GOVERNANCE.md and add a link in docs/DEPLOYMENT.md. Replace the obsolete release-flow paragraph there with the text in section 8 below.

RUN IN WSL (read-only checks apart from init downloading providers; no AWS actions):

```bash
cd ~/cloud-lab/cloudpulse-aws-platform
git status --short --branch
git --no-pager diff -- .github/workflows/deploy.yml
git diff --check
terraform fmt -check -recursive infra
terraform -chdir=infra/bootstrap init -backend=false -lockfile=readonly
terraform -chdir=infra/bootstrap validate
terraform -chdir=infra/environments/dev init -backend=false -lockfile=readonly
terraform -chdir=infra/environments/dev validate
terraform -chdir=infra/environments/prod init -backend=false -lockfile=readonly
terraform -chdir=infra/environments/prod validate
```

Check both verification scripts separately:

```bash
bash -n scripts/wait-for-rollout.sh
bash -n scripts/smoke-test.sh
```

If formatting fails, examine the affected file; use terraform fmt on it then inspect the diff. If actionlint is installed, run:

```bash
actionlint .github/workflows/deploy.yml
```

If actionlint is not installed, use the official actionlint release to install it later. The new workflow is not reachable on a feature branch, and CI validation of Terraform does not prove a GitHub deployment workflow executes correctly. Do not dispatch Deploy AWS. Inspect the full diff, stage only intended files and commit on reviewable-terraform-plans. Use the established PR/CI process after reviewing the changes. Do not claim live verification yet.

## 2. How the workflow works

1. A manually triggered workflow accepts dev or prod and only runs its jobs when the selected ref is main. Environment-level rules and AWS trust policies must also enforce this.
2. The plan job uses dev-plan or prod-plan, a restricted planning role, and Terraform 1.16.2 with the committed provider locks. It initializes the existing backend.
3. It discovers the already-created ECR repository, builds and pushes an immutable image tag, and resolves the content digest. It does not create or modify Terraform-managed infrastructure. Pushing an image and taking a Terraform state lock are still AWS writes.
4. It generates a binary plan and puts it in a separate private, versioned S3 bucket encrypted with SSE-S3. Public GitHub logs/summary receive only operation counts, identifiers and hashes, not full plan values. Plan/apply diagnostic logs are suppressed and local temporary files deleted; reproduce failures in a private session rather than publishing logs. Other tool/application logs must still be reviewed for accidental sensitive data before sharing.
5. The deploy job depends on plan; prod's required reviewer must inspect the private plan before approving. Dev does not require reviewer approval unless you configure it. The prod gate controls infrastructure apply, not image publishing. The GitHub gate cannot prove that a human actually read the plan; that is the review procedure.
6. The deploy job authenticates with a different IAM role, checks backend consistency, plan freshness (six hours), run attempt, exact S3 object version and SHA-256, then applies the saved binary without recalculating the plan or overriding variables. Terraform's state locking and stale-plan check remain active. Out-of-band cloud drift not reflected in state can still cause a failure or stale assumptions.
7. Rolling deployment, public smoke tests and private SSM database verification check instance health, application version, access restrictions and database status. A failed apply or verification does not automatically roll back; use a fresh reviewed recovery plan.

The planning and deployment jobs use the same commit, operating system image, Terraform version and lock files. Do not retry only failed deploy jobs: start a new complete workflow and review a freshly generated plan. An approval can sit pending longer than six hours, but the apply job refuses the expired plan. S3 version pinning and checksums detect substitution; they do not establish trust in compromised workflow code. Protect main, review changes, and restrict environment administration.

## 3. GitHub setup — offline from AWS, but not yet executed

Environments: dev-plan, prod-plan, dev, prod. Restrict every one to branch main (custom allowed deployment branch, not tags). The prod environment already has an Olivier reviewer and administrator bypass disabled per terminal output; recheck branch policy and reviewer before live use. Do not require a reviewer on prod-plan if the intended review is after the plan. Self-review is fine for a personal demonstration, not independent commercial approval. For real separation of duties assign an independent reviewer and prevent self-review. Protect main with required CI and code review where feasible.

Per environment configure the following **later** with values from the restored AWS account. Never paste values into chat or commit them.

| Setting | dev-plan / prod-plan | dev / prod |
|---|---|---|
| Secret AWS_ROLE_ARN | Separate restricted planning role per environment | Separate deployment role per environment |
| Secret TF_STATE_BUCKET | Existing private state bucket | Identical bucket to corresponding plan environment |
| Secret TF_PLAN_BUCKET | New private plan bucket | Same plan bucket as corresponding plan environment |
| Variable AWS_ACCOUNT_ID | Expected 12-digit account | Same expected account |
| Secret ACM_CERTIFICATE_ARN | Optional prod-plan only | Not needed by apply |
| Secret ALARM_EMAIL | Optional prod-plan only | Not needed by apply |

All four environments need explicit main-only branch policies; the workflow guard alone cannot protect against someone modifying workflow code on another branch. Use GitHub UI or API to configure these, and inspect the policies. The newly created prod gate is already configured, but actual run behavior must be proven later. Do not reuse the existing dev deploy role for dev-plan.

## 4. AWS prerequisites — future only, do not execute now

Restore access, confirm account/region and budget, inspect existing resources/state before creating anything. Review and apply the bootstrap change using a trusted operator and the existing bootstrap state; never recreate a bucket/state blindly. Add a unique plan_bucket_name when reviewing the bootstrap plan. plan-storage.tf is opt-in (null default means no plan bucket), does not modify the existing state bucket, blocks public access, encrypts objects, enforces TLS and enables versioning. Its lifecycle expires current versions after one day and noncurrent versions after one day; removal is asynchronous, not a guaranteed immediate purge. The workflow's six-hour freshness guard is separate. Check bucket owner, versioning, encryption, public access block, lifecycle rules, and access permissions after bootstrap. Review any retention/compliance requirements. No raw plan, state, JSON, output log or credentials in public artifacts, git, screenshots or Loom. Keep private local review files outside the repo with restrictive permissions.

### IAM separation

Create separate roles with OIDC trust per GitHub environment. Trust only sts:AssumeRoleWithWebIdentity from the existing GitHub OIDC provider, audience sts.amazonaws.com, exact subject repo:Olivierg98/cloudpulse-aws-platform:environment:prod-plan (change suffix for each role). Environment subjects do not encode the ref, so the environment main-only policy is essential. Verify trust policy against actual token claims, and reject cross-environment access. The deploy role needs a maximum session duration of at least 7200 seconds for the configured apply session.

Scope permissions by resource, region and environment; the complete read/write inventory requires auditing the actual platform module and existing IAM policies. The workflow does not provision or enforce these IAM roles itself. Do not grant AdministratorAccess or reuse the write role for planning.

- Planning role: read-only AWS service operations needed by Terraform refresh/data sources; state bucket ListBucket limited to environment prefix and GetObject on its state file, plus GetObject/PutObject/DeleteObject for its .tflock file. No PutObject to the state file and no infrastructure mutation permissions. ECR GetAuthorizationToken (resource * as required) and DescribeRepositories, DescribeImages, BatchCheckLayerAvailability, InitiateLayerUpload, UploadLayerPart, CompleteLayerUpload and PutImage scoped to the existing environment repository. No ECR create/delete. Plan bucket GetBucketVersioning and GetBucketPublicAccessBlock on the bucket; PutObject to plans/dev/* or plans/prod/* only, restricted to encrypted transport and AES256. No GetObjectVersion or DeleteObjectVersion on saved plans required by planning.
- Deploy role: same backend access plus PutObject to the environment state, GetObjectVersion on only its plan prefix, and scoped permissions to manage the actual Terraform resources and verify ASG refreshes. Do not allow overwriting plan objects. Scope iam:PassRole to specific instance roles. Verify AWS service dependencies (including IAM, ECR, EC2, ELB, RDS, Secrets Manager, monitoring, WAF, GuardDuty and budget) against the module; no unverified policy is supplied as deploy-ready.
- Reviewer role: private authenticated access to GetObjectVersion for the relevant plan prefix, no write or infrastructure modification. Fetch bucket name privately. Separate initial-provisioning/operator permission, not the routine planning role.
- Bootstrap operator: separately authorized creation/configuration of state and plan buckets with reviewed saved plans and audited access. Review bootstrap state safety and storage policies before any changes.
- Consider explicit IAM denies/boundaries, logging of sensitive bucket access and separate AWS accounts for prod/dev in a real service. These are not implemented here.

Check the roles via non-mutating tests and permissions analysis; test denial of wrong environment, wrong account, other branches, plan writes by deploy role, and infrastructure writes by plan role. Some providers may require additional read permissions or optional operations. Test least privilege before any live apply; do not blindly add permissions. Verify S3 bucket policies do not introduce broader cross-account/public access.

## 5. One-time ECR provisioning — future only

The existing module owns ECR; no state migration is proposed. If cloudpulse-dev or cloudpulse-prod already exists, confirm its Terraform state ownership; do not re-create or import without review. If missing, provision ECR through a separate authorized, reviewed targeted plan using the correct environment backend and state. This is an exceptional bootstrap operation, not routine deployment. Use a trusted local terminal outside public logs. Target module.platform.aws_ecr_repository.app only; inspect the exact saved plan to ensure only intended ECR changes/dependencies are present; reject unexpected updates/deletes. The placeholder image is supplied solely to satisfy the required prod variable, not to launch the application. If Terraform proposes anything beyond intended ECR setup, stop. Apply that exact saved plan only after explicit review/approval; in a company use independent reviewer and audited change authorization. This local initial provisioning is not enforced by the GitHub prod gate.

FUTURE EXAMPLE — DO NOT RUN NOW. Once credentials, state and backend are restored and confirmed, from repo root choose one environment, working in a dedicated secure local session:

```bash
# Select dev first; prod only after dev has been verified.
TARGET_ENV=dev
TF_DIR="infra/environments/$TARGET_ENV"
# TF_STATE_BUCKET must already be set privately to the correct existing state bucket.
: "${TF_STATE_BUCKET:?Set the verified state bucket privately first}"
umask 077
WORK=$(mktemp -d)
sed "s/REPLACE_WITH_STATE_BUCKET/$TF_STATE_BUCKET/g" "$TF_DIR/backend.tf.example" > "$TF_DIR/backend.tf"
terraform -chdir="$TF_DIR" init -lockfile=readonly
terraform -chdir="$TF_DIR" plan -target=module.platform.aws_ecr_repository.app \
  -var='app_image=public.ecr.aws/docker/library/nginx:stable-alpine' \
  -out="$WORK/ecr.tfplan"
terraform -chdir="$TF_DIR" show "$WORK/ecr.tfplan"
```

Stop here for approval; do not run the next line automatically.

FUTURE ONLY, after explicit approval of exact targeted plan:

```bash
terraform -chdir="$TF_DIR" apply "$WORK/ecr.tfplan"
rm -f "$WORK/ecr.tfplan"
rmdir "$WORK"
```

Review the bootstrap plan and ECR cost separately. Routine workflow discovers ECR using its name cloudpulse-dev or cloudpulse-prod (verify local.name and actual resource names); no targeted apply remains in deploy.yml.

## 6. Private production plan review — future only

Open the plan job's GitHub summary. Record environment, commit, private object key, exact S3 version ID, SHA-256 and creation time. Counts alone are not sufficient. Authenticate privately as the reviewer (not the deployment role), set PLAN_BUCKET, PLAN_KEY, PLAN_VERSION and PLAN_HASH from the trusted setup/summary, and use a private checkout of the exact commit on Linux x86_64 with Terraform 1.16.2. Initialize providers without the backend. Example commands below are for later only; do not enter secret values into chat.

```bash
umask 077
REVIEW_DIR=$(mktemp -d)
# Use a private local workspace at the commit noted in the workflow summary.
TF_DIR=infra/environments/prod
: "${PLAN_BUCKET:?Set private plan bucket}"
: "${PLAN_KEY:?Set object key from plan summary}"
: "${PLAN_VERSION:?Set object version from plan summary}"
: "${PLAN_HASH:?Set SHA-256 from plan summary}"
aws s3api get-object --bucket "$PLAN_BUCKET" --key "$PLAN_KEY" \
  --version-id "$PLAN_VERSION" "$REVIEW_DIR/deploy.tfplan" >/dev/null
printf '%s  %s\n' "$PLAN_HASH" "$REVIEW_DIR/deploy.tfplan" | sha256sum --check
terraform -chdir="$TF_DIR" init -backend=false -lockfile=readonly
terraform -chdir="$TF_DIR" show -no-color "$REVIEW_DIR/deploy.tfplan"
```

Verify the account, environment, commit, immutable app_image digest, additions, updates, deletions/replacements, security rules, IAM, costs, data protection, and impact on availability. Check the full output, not just counts. If the plan is missing, invalid, unexpected or over six hours old, reject the GitHub deployment and start a new run. Otherwise approve the waiting prod deployment via GitHub, recording what you reviewed in the approval comment without secrets. Remove the private file after review (rm -f "$REVIEW_DIR/deploy.tfplan"; rmdir "$REVIEW_DIR"). Never run apply from the reviewer terminal. A production deployment can still fail after approval; review is a control, not a guarantee.

## 7. Live acceptance criteria — pending until AWS reactivation

- Confirm Terraform 1.16.2 is actually available to GitHub runners; local output alone is not a remote test.
- Verify plan storage/IAM policies, required approval, main restriction on all four environments, and distinct role identities; verify plan/apply use the same state backend.
- Confirm a feature-branch deployment cannot execute or assume environment roles; check branch protections.
- Deploy dev twice; confirm correct digest, launch template refresh and smoke tests.
- Demonstrate prod approval waits after planning and before applying; reject one plan; show no apply occurred. Use controlled cost estimates and explicit consent before any production run.
- Demonstrate wrong hash, expired or stale plan rejection, and fresh plan review after failed release. Do not induce faults on production.
- Run instance-loss and bad-release recovery drills in dev, measure times and capture sanitized evidence. Check teardown costs, snapshots, state/plan bucket retention, ECR storage and any remaining billable services.
- Record offline checks, live evidence and limitations. This change does not resolve all of Michael's other findings (Nginx/local health-check mismatch, full action SHA pinning, full workflow hardening, public database endpoint, and smaller recommendations). The action tags are deliberately retained for finding #5.

## 8. Suggested replacement release-flow text for docs/DEPLOYMENT.md

Routine Deploy AWS is triggered manually from main. Initial ECR provisioning and private plan storage setup are separate reviewed bootstrap operations. The planning job builds and pushes an immutable image, resolves the digest and generates a saved Terraform plan. The encrypted, versioned saved plan is retained privately in S3 for review. The production deployment job waits for the environment's required reviewer; it validates the plan's version, checksum, freshness and backend, then applies that exact plan and runs rolling deployment and smoke-test verification. Development uses the same saved-plan flow; a reviewer is required only if its environment is configured with one. See DEPLOYMENT-GOVERNANCE.md for prerequisites, secure plan-review steps, IAM requirements and pending live verification. Do not claim approvals or successful deployment until tested.

Rollback should use a newly generated, reviewed plan selecting the previous healthy immutable digest, then run rollout and version-aware smoke tests. The current workflow automatically builds a new image; selecting an existing digest for rollback still requires a separately reviewed procedure or a future explicit rollback workflow. Do not bypass production approval.

## Private database verification

The public database endpoint must return HTTP 403.
Private database checks are executed through AWS Systems
Manager on every targeted application instance.

Development expects no configured database. Production
requires successful PostgreSQL connectivity.

### AWS prerequisites

- Provision the predefined SSM documents in infra/bootstrap.
- Verify SSM Agent registration and network connectivity.
- Restrict deployment roles to their own environment.
- Allow ssm:SendCommand only for the matching CloudPulse
  verification document and EC2 instances tagged
  Project=cloudpulse and Environment=dev or prod.
- Allow ssm:GetCommandInvocation to read command results.
- Do not grant unrestricted SSM shell execution.
- Keep SSM document modification permissions separate.
- Verify that cross-environment command execution is denied.

Local regression and mock tests have passed. Live AWS
permissions, connectivity and execution remain unverified.

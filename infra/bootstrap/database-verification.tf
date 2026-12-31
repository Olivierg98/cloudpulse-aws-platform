resource "aws_ssm_document" "database_verification" {
  for_each = toset(["dev", "prod"])

  name            = "CloudPulse-VerifyDatabase-${each.key}"
  document_type   = "Command"
  document_format = "JSON"

  content = jsonencode({
    schemaVersion = "2.2"
    description   = "Verify private CloudPulse database status"
    mainSteps = [{
      action = "aws:runShellScript"
      name   = "verifyDatabase"
      inputs = {
        timeoutSeconds = "60"
        runCommand = [<<-SHELL
          set -eu
          docker exec -i cloudpulse python - "${each.key}" <<'PY'
          import json
          import os
          import sys
          import urllib.request

          environment = sys.argv[1]
          expected = environment == "prod"

          try:
              with urllib.request.urlopen(
                  "http://127.0.0.1:8000/api/database",
                  timeout=20
              ) as response:
                  result = json.load(response)

              if os.getenv("ENVIRONMENT") != environment:
                  sys.exit("Environment mismatch")

              if result != {"configured": expected, "reachable": expected}:
                  sys.exit("Database status mismatch")

          except Exception:
              sys.exit("Database verification failed")

          print("Private database verification passed")
          PY
        SHELL
        ]
      }
    }]
  })
}

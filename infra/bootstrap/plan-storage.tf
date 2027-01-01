# Add to infra/bootstrap/; opt in when AWS is reactivated.
variable "plan_bucket_name" {
  description = "Globally unique private bucket for short-lived CloudPulse saved plans; null disables it."
  type        = string
  default     = null
}

resource "aws_s3_bucket" "plans" {
  count         = var.plan_bucket_name == null ? 0 : 1
  bucket        = var.plan_bucket_name
  force_destroy = false
}

resource "aws_s3_bucket_public_access_block" "plans" {
  count                   = var.plan_bucket_name == null ? 0 : 1
  bucket                  = aws_s3_bucket.plans[count.index].id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_versioning" "plans" {
  count  = var.plan_bucket_name == null ? 0 : 1
  bucket = aws_s3_bucket.plans[count.index].id
  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "plans" {
  count  = var.plan_bucket_name == null ? 0 : 1
  bucket = aws_s3_bucket.plans[count.index].id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_policy" "plans_tls" {
  count  = var.plan_bucket_name == null ? 0 : 1
  bucket = aws_s3_bucket.plans[count.index].id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid       = "DenyInsecureTransport"
      Effect    = "Deny"
      Principal = "*"
      Action    = "s3:*"
      Resource  = [aws_s3_bucket.plans[count.index].arn, "${aws_s3_bucket.plans[count.index].arn}/*"]
      Condition = {
        Bool = { "aws:SecureTransport" = "false" }
      }
    }]
  })
}

resource "aws_s3_bucket_lifecycle_configuration" "plans" {
  count  = var.plan_bucket_name == null ? 0 : 1
  bucket = aws_s3_bucket.plans[count.index].id

  depends_on = [aws_s3_bucket_versioning.plans]

  rule {
    id     = "expire-saved-plans"
    status = "Enabled"
    filter {
      prefix = "plans/"
    }
    expiration {
      days = 1
    }
    noncurrent_version_expiration {
      noncurrent_days = 1
    }
  }

  rule {
    id     = "remove-expired-delete-markers"
    status = "Enabled"
    filter {
      prefix = "plans/"
    }
    expiration {
      expired_object_delete_marker = true
    }
  }
}

output "plan_bucket" {
  description = "Private saved-plan bucket, when configured."
  value       = try(aws_s3_bucket.plans[0].bucket, null)
}

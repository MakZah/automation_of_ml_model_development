terraform {
  required_providers {
    yandex = { source = "yandex-cloud/yandex" }
  }
}
variable "bucket_name" { type = string }
resource "yandex_storage_bucket" "artifacts" {
  bucket = var.bucket_name
  anonymous_access_flags {
    read        = false
    list        = false
    config_read = false
  }
  versioning { enabled = true }
}
output "bucket_name" { value = yandex_storage_bucket.artifacts.bucket }

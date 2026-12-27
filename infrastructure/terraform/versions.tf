terraform {
  required_version = ">= 1.5.0"
  required_providers {
    yandex = { source = "yandex-cloud/yandex", version = ">= 0.130.0" }
  }
  # Bootstrap the bucket first, then supply backend.hcl to terraform init.
  backend "s3" {}
}
provider "yandex" {
  cloud_id  = var.cloud_id
  folder_id = var.folder_id
  zone      = var.zone
}

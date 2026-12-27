terraform {
  required_version = ">= 1.5.0"
  required_providers {
    helm = { source = "hashicorp/helm", version = ">= 2.14, < 3.0" }
  }
}
provider "helm" {
  kubernetes { config_path = var.kubeconfig_path }
}
variable "kubeconfig_path" { type = string }
module "monitoring" {
  source    = "../terraform/modules/monitoring"
  namespace = "monitoring"
}

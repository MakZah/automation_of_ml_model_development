terraform {
  required_providers {
    yandex = { source = "yandex-cloud/yandex" }
  }
}
variable "environment" { type = string }
variable "zone" { type = string }
variable "network_id" { type = string }
variable "subnet_id" { type = string }
variable "security_group_id" { type = string }
variable "cluster_service_account_id" { type = string }
variable "node_service_account_id" { type = string }
variable "kubernetes_version" { type = string }
variable "enable_gpu" { type = bool }
variable "gpu_platform_id" { type = string }
resource "yandex_kubernetes_cluster" "main" {
  name                    = "credit-${var.environment}"
  network_id              = var.network_id
  service_account_id      = var.cluster_service_account_id
  node_service_account_id = var.node_service_account_id
  master {
    version            = var.kubernetes_version
    public_ip          = false
    security_group_ids = [var.security_group_id]
    zonal {
      subnet_id = var.subnet_id
      zone      = var.zone
    }
  }
  network_policy_provider = "CALICO"
}
resource "yandex_kubernetes_node_group" "cpu" {
  cluster_id = yandex_kubernetes_cluster.main.id
  name       = "credit-${var.environment}-cpu"
  version    = var.kubernetes_version
  instance_template {
    platform_id = "standard-v3"
    network_interface {
      subnet_ids         = [var.subnet_id]
      nat                = true
      security_group_ids = [var.security_group_id]
    }
    resources {
      cores  = 4
      memory = 8
    }
    boot_disk {
      type = "network-ssd"
      size = 64
    }
  }
  scale_policy {
    auto_scale {
      min     = 1
      initial = 2
      max     = 4
    }
  }
  allocation_policy {
    location { zone = var.zone }
  }
}
resource "yandex_kubernetes_node_group" "gpu" {
  count       = var.enable_gpu ? 1 : 0
  cluster_id  = yandex_kubernetes_cluster.main.id
  name        = "credit-${var.environment}-gpu"
  version     = var.kubernetes_version
  node_labels = { workload = "gpu" }
  instance_template {
    platform_id = var.gpu_platform_id
    network_interface {
      subnet_ids         = [var.subnet_id]
      nat                = true
      security_group_ids = [var.security_group_id]
    }
    resources {
      cores  = 8
      memory = 32
      gpus   = 1
    }
    boot_disk {
      type = "network-ssd"
      size = 96
    }
  }
  scale_policy {
    fixed_scale { size = 1 }
  }
  allocation_policy {
    location { zone = var.zone }
  }
}
output "cluster_id" { value = yandex_kubernetes_cluster.main.id }

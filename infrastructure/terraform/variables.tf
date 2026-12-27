variable "cloud_id" { type = string }
variable "folder_id" { type = string }
variable "zone" { type = string }
variable "environment" { type = string }
variable "cluster_service_account_id" { type = string }
variable "node_service_account_id" { type = string }
variable "kubernetes_version" { type = string }
variable "artifact_bucket_name" { type = string }
variable "enable_gpu" {
  type    = bool
  default = false
}
variable "gpu_platform_id" {
  type    = string
  default = "gpu-standard-v3"
}

variable "access_cidrs" { type = list(string) }

module "vpc" {
  source       = "./modules/vpc"
  access_cidrs = var.access_cidrs
  environment  = var.environment
  zone         = var.zone
}
module "kubernetes" {
  source                     = "./modules/kubernetes"
  environment                = var.environment
  zone                       = var.zone
  network_id                 = module.vpc.network_id
  subnet_id                  = module.vpc.subnet_id
  security_group_id          = module.vpc.security_group_id
  cluster_service_account_id = var.cluster_service_account_id
  node_service_account_id    = var.node_service_account_id
  kubernetes_version         = var.kubernetes_version
  enable_gpu                 = var.enable_gpu
  gpu_platform_id            = var.gpu_platform_id
}
module "storage" {
  source      = "./modules/storage"
  bucket_name = var.artifact_bucket_name
}
output "cluster_id" { value = module.kubernetes.cluster_id }
output "storage_bucket" { value = module.storage.bucket_name }

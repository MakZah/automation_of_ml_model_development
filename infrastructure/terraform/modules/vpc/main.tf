terraform {
  required_providers {
    yandex = { source = "yandex-cloud/yandex" }
  }
}
variable "environment" { type = string }
variable "zone" { type = string }
variable "access_cidrs" { type = list(string) }
resource "yandex_vpc_network" "main" { name = "credit-${var.environment}" }
resource "yandex_vpc_subnet" "main" {
  name           = "credit-${var.environment}"
  zone           = var.zone
  network_id     = yandex_vpc_network.main.id
  v4_cidr_blocks = ["10.20.0.0/16"]
}
resource "yandex_vpc_security_group" "cluster" {
  name       = "credit-${var.environment}"
  network_id = yandex_vpc_network.main.id
  ingress {
    protocol          = "ANY"
    predefined_target = "self_security_group"
    description       = "Cluster internal traffic"
  }
  ingress {
    protocol          = "TCP"
    predefined_target = "loadbalancer_healthchecks"
    description       = "Cloud load balancer health checks"
  }
  ingress {
    protocol       = "TCP"
    port           = 6443
    v4_cidr_blocks = var.access_cidrs
    description    = "Kubernetes API from authorized networks"
  }
  ingress {
    protocol       = "TCP"
    from_port      = 30000
    to_port        = 32767
    v4_cidr_blocks = var.access_cidrs
    description    = "Ingress NodePorts from authorized networks"
  }
  egress {
    protocol       = "ANY"
    v4_cidr_blocks = ["0.0.0.0/0"]
    description    = "Outbound access for images and updates"
  }
}
output "network_id" { value = yandex_vpc_network.main.id }
output "subnet_id" { value = yandex_vpc_subnet.main.id }
output "security_group_id" { value = yandex_vpc_security_group.cluster.id }

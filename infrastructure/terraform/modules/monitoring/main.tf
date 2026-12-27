terraform {
  required_providers {
    helm = { source = "hashicorp/helm", version = ">= 2.14, < 3.0" }
  }
}
variable "namespace" { type = string }
resource "helm_release" "prometheus" {
  name             = "monitoring"
  repository       = "https://prometheus-community.github.io/helm-charts"
  chart            = "kube-prometheus-stack"
  version          = "96.11.0"
  timeout          = 900
  depends_on       = [helm_release.loki]
  namespace        = var.namespace
  create_namespace = true
  wait             = true
  set {
    name  = "grafana.sidecar.dashboards.searchNamespace"
    value = "ALL"
  }
  set {
    name  = "grafana.additionalDataSources[0].name"
    value = "Loki"
  }
  set {
    name  = "grafana.additionalDataSources[0].type"
    value = "loki"
  }
  set {
    name  = "grafana.additionalDataSources[0].url"
    value = "http://loki.${var.namespace}.svc.cluster.local:3100"
  }
  set {
    name  = "grafana.additionalDataSources[0].access"
    value = "proxy"
  }
}
resource "helm_release" "loki" {
  name             = "loki"
  repository       = "https://grafana.github.io/helm-charts"
  chart            = "loki-stack"
  version          = "2.10.3"
  timeout          = 900
  namespace        = var.namespace
  create_namespace = true
  set {
    name  = "promtail.enabled"
    value = "true"
  }
  set {
    name  = "grafana.enabled"
    value = "false"
  }
  set {
    name  = "grafana.sidecar.datasources.enabled"
    value = "false"
  }
}

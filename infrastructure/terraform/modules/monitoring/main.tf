terraform {
  required_providers {
    helm = { source = "hashicorp/helm", version = ">= 2.14, < 3.0" }
  }
}
variable "namespace" { type = string }
variable "local_alert_webhook_url" {
  type    = string
  default = ""
}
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
  values = var.local_alert_webhook_url == "" ? [] : [yamlencode({
    alertmanager = {
      config = {
        global = { resolve_timeout = "5m" }
        route = {
          receiver        = "local-webhook"
          group_by        = ["alertname"]
          group_wait      = "10s"
          group_interval  = "1m"
          repeat_interval = "4h"
          routes          = [{ receiver = "null", matchers = ["alertname = \"Watchdog\""] }]
        }
        receivers = [
          { name = "null" },
          { name = "local-webhook", webhook_configs = [{ url = var.local_alert_webhook_url, send_resolved = true }] }
        ]
      }
    }
  })]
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
  values = [yamlencode({
    promtail = {
      service = { enabled = true }
      serviceMonitor = {
        enabled = true
        labels  = { release = "monitoring" }
      }
      config = {
        snippets = {
          pipelineStages = [
            { cri = {} },
            { match = {
              selector = "{namespace=\"credit-scoring\",app=\"credit-scoring-api\"} |~ \"(?i)error\""
              stages = [{ metrics = {
                credit_api_error_logs = {
                  type        = "Counter"
                  description = "API log lines containing error"
                  config      = { match_all = true, action = "inc" }
                }
              } }]
            } }
          ]
        }
      }
    }
  })]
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

terraform {
  required_version = ">= 1.5.0"
  required_providers {
    kubernetes = {
      source  = "hashicorp/kubernetes"
      version = ">= 2.27.0"
    }
  }
}

provider "kubernetes" {
  # Uses your local kubeconfig by default.
}

variable "namespace" {
  type    = string
  default = "enterprise-search"
}

variable "backend_image" {
  type    = string
  default = "enterprise-search-backend:latest"
}

variable "frontend_image" {
  type    = string
  default = "enterprise-search-frontend:latest"
}

resource "kubernetes_namespace" "ns" {
  metadata {
    name = var.namespace
  }
}

resource "kubernetes_secret" "neo4j_auth" {
  metadata {
    name      = "neo4j-auth"
    namespace = kubernetes_namespace.ns.metadata[0].name
  }
  data = {
    password = "neo4jpassword"
  }
  type = "Opaque"
}

resource "kubernetes_deployment" "backend" {
  metadata {
    name      = "enterprise-search-backend"
    namespace = kubernetes_namespace.ns.metadata[0].name
    labels = {
      app = "enterprise-search-backend"
    }
  }
  spec {
    replicas = 1
    selector {
      match_labels = {
        app = "enterprise-search-backend"
      }
    }
    template {
      metadata {
        labels = {
          app = "enterprise-search-backend"
        }
      }
      spec {
        container {
          name  = "backend"
          image = var.backend_image
          port {
            container_port = 8000
          }
          env {
            name  = "DATA_DIR"
            value = "/data"
          }
          env {
            name  = "NEO4J_URI"
            value = "bolt://neo4j.${var.namespace}.svc.cluster.local:7687"
          }
          env {
            name  = "NEO4J_USER"
            value = "neo4j"
          }
          env {
            name = "NEO4J_PASSWORD"
            value_from {
              secret_key_ref {
                name = kubernetes_secret.neo4j_auth.metadata[0].name
                key  = "password"
              }
            }
          }
        }
      }
    }
  }
}

resource "kubernetes_service" "backend" {
  metadata {
    name      = "backend"
    namespace = kubernetes_namespace.ns.metadata[0].name
  }
  spec {
    selector = {
      app = kubernetes_deployment.backend.metadata[0].labels.app
    }
    port {
      port        = 8000
      target_port = 8000
    }
  }
}


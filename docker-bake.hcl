# docker buildx bake — every image of the product, multi-arch, with SBOM and provenance.
# Native CI exports each Next image by digest before assigning the joint version tag.
variable "NATIVE_BY_DIGEST" { default = "false" }
variable "TAG" { default = "dev" }
variable "REGISTRY" { default = "ghcr.io/resana-ai/pazir" }
variable "MIRROR" { default = "docker.io" }
# the CA of a TLS-intercepting proxy, mounted as the optional build secret `ca` (empty: none)
variable "BUILD_CA_FILE" { default = "deploy/docker/no-ca.pem" }

group "default" { targets = ["api", "journeys", "web", "portal"] }

target "_python" {
  dockerfile = "deploy/docker/python.Dockerfile"
  platforms  = ["linux/amd64", "linux/arm64"]
  attest     = ["type=provenance,mode=max", "type=sbom"]
  args       = { MIRROR = MIRROR }
  secret     = ["id=ca,src=${BUILD_CA_FILE}"]
}

target "_next" {
  dockerfile = "deploy/docker/next.Dockerfile"
  platforms  = ["linux/amd64", "linux/arm64"]
  attest     = ["type=provenance,mode=max", "type=sbom"]
  args       = { MIRROR = MIRROR }
  secret     = ["id=ca,src=${BUILD_CA_FILE}"]
}

target "api" {
  inherits = ["_python"]
  args     = { APP = "api" }
  tags     = ["${REGISTRY}/api:${TAG}"]
}

target "web" {
  inherits = ["_next"]
  args     = { APP = "web" }
  tags     = NATIVE_BY_DIGEST == "true" ? [] : ["${REGISTRY}/web:${TAG}"]
}

target "journeys" {
  inherits = ["_python"]
  args     = { APP = "journeys" }
  tags     = ["${REGISTRY}/journeys:${TAG}"]
}

target "portal" {
  inherits = ["_next"]
  args     = { APP = "portal" }
  tags     = NATIVE_BY_DIGEST == "true" ? [] : ["${REGISTRY}/portal:${TAG}"]
}

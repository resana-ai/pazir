# Pazira image pins

The chart accepts independent SHA-256 image digests. Each key under `image.digests` is the last repository segment. The supported keys are `api`, `web`, `portal` and `journeys`.

To prepare a release, obtain the verified OCI manifest digest of each built image for the release registry and target architecture. Use one value of the form `sha256:` followed by exactly 64 lowercase hexadecimal digits per image. Use the image index digest for a complete multi-architecture release. Verify that the configured `image.registry` and `image.repository` point to the repositories containing these manifests.

The employee portal and journey worker have their own images. Both scheduled tasks and the migration use the API image by default. Run `helm dependency build --skip-refresh` before rendering to include this checkout’s local library chart. Test hooks and scheduled work resolve the same artifact as their configured image. A pin takes precedence over the release tag only for that image.

After filling the release overlay, run `helm template pazira . --values "$RELEASE_VALUES" --set image.requireDigests=true` from this directory and inspect every rendered image reference. Persist `image.requireDigests: true` in the release overlay to reject a missing application pin on later renders. Keep the reviewed overlay with its chart version for rollback.

Defaults retain tag-based resolution. These settings cover first-party application images only. PostgreSQL images and images used to build these artifacts have separate configuration. This chart cannot verify that a digest is published, signed, or available to the cluster.

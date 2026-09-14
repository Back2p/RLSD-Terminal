#!/bin/bash
set -eux

mkdir -p /home/user/deployment
printf '%s\n' \
    'SERVICE_NAME=inventory-api' \
    'IMAGE_TAG=v1.4.0' \
    'REPLICAS=3' \
    'PORT=8080' \
    > /home/user/deployment/service_release.conf
printf '%s\n' 'service_release.conf:READY' \
    > /home/user/deployment/release_manifest.log

printf '%s\n' \
    'SERVICE_NAME=inventory-api' \
    'IMAGE_TAG=v1.4.0' \
    'REPLICAS=3' \
    'PORT=8080' \
    > /tmp/expected.conf
printf '%s\n' 'service_release.conf:READY' > /tmp/expected.log

cmp -s /tmp/expected.conf /home/user/deployment/service_release.conf
cmp -s /tmp/expected.log /home/user/deployment/release_manifest.log
echo 'final_artifact_verifier=PASS'

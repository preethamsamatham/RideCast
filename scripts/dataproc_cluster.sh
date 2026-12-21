#!/usr/bin/env bash
# RC-20: create or delete the ephemeral Dataproc cluster (D-013).
# Terraform owns what outlives the cluster (APIs, network, IAM); this script owns the cluster.
# Usage: scripts/dataproc_cluster.sh create|delete [cluster-name]
set -euo pipefail

PROJECT="ridecast-dev"
REGION="us-central1"
ACTION="${1:-}"
CLUSTER="${2:-}"

SA="rc-dataproc@${PROJECT}.iam.gserviceaccount.com"
SUBNET="rc-dataproc-${REGION}"
BUCKET="${PROJECT}-temp"
IMAGE="4.0-debian13"
MACHINE="e2-standard-2"   # 2 vCPU, 8 GB; 4 of them = our 8-vCPU E2 quota

create() {
  CLUSTER="${CLUSTER:-rc-clean-$(date +%Y%m%d-%H%M)}"   # default: a new name per run
  echo "Creating $CLUSTER"
  gcloud dataproc clusters create "$CLUSTER" \
    --project="$PROJECT" \
    --region="$REGION" \
    --image-version="$IMAGE" \
    --subnet="$SUBNET" \
    --no-address \
    --service-account="$SA" \
    --scopes=cloud-platform \
    --bucket="$BUCKET" \
    --temp-bucket="$BUCKET" \
    --master-machine-type="$MACHINE" \
    --master-boot-disk-size=50GB \
    --num-workers=2 \
    --worker-machine-type="$MACHINE" \
    --worker-boot-disk-size=50GB \
    --num-secondary-workers=1 \
    --secondary-worker-type=spot \
    --secondary-worker-boot-disk-size=50GB \
    --enable-component-gateway \
    --properties=spark:spark.sql.defaultCatalog=spark_catalog \
    --max-idle=10m \
    --max-age=2h \
    --labels=project=ridecast,env=dev,owner=preetham,story=rc-20
}

delete() {
  : "${CLUSTER:?give the name of the cluster to delete}"
  gcloud dataproc clusters delete "$CLUSTER" \
    --project="$PROJECT" \
    --region="$REGION" \
    --quiet
}

case "$ACTION" in
  create) create ;;
  delete) delete ;;
  *)
    echo "Usage: $0 create|delete [cluster-name]" >&2
    exit 2
    ;;
esac

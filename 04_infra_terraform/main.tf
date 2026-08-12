provider "aws" {
  # region intentionally not hardcoded - set via AWS_REGION env var or a
  # tfvars file per environment, so this module isn't tied to one region
}

resource "aws_eks_node_group" "gpu" {
  cluster_name    = var.cluster_name
  node_group_name = "${var.cluster_name}-gpu-inference"
  node_role_arn   = var.node_role_arn
  subnet_ids      = var.subnet_ids

  instance_types = var.instance_types
  capacity_type  = var.capacity_type
  ami_type       = var.ami_type
  disk_size      = var.disk_size_gb

  scaling_config {
    desired_size = var.desired_size
    min_size     = var.min_size
    max_size     = var.max_size
  }

  labels = var.labels

  dynamic "taint" {
    for_each = var.taints
    content {
      key    = taint.value.key
      value  = taint.value.value
      effect = taint.value.effect
    }
  }

  # cluster-autoscaler / Karpenter is expected to own desired_size day to
  # day based on pending pods - terraform shouldn't fight it back down to
  # this value on every apply
  lifecycle {
    ignore_changes = [scaling_config[0].desired_size]
  }

  tags = merge(var.tags, {
    "purpose" = "gpu-model-serving"
  })
}

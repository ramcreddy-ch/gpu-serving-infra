variable "cluster_name" {
  description = "Name of the existing EKS cluster this node group attaches to"
  type        = string
}

variable "subnet_ids" {
  description = "Private subnet IDs (with NAT egress for pulling images/drivers) for the GPU nodes"
  type        = list(string)

  validation {
    condition     = length(var.subnet_ids) > 0
    error_message = "at least one subnet is required."
  }
}

variable "node_role_arn" {
  description = "IAM role ARN for the node group - needs AmazonEKSWorkerNodePolicy, AmazonEKS_CNI_Policy, and AmazonEC2ContainerRegistryReadOnly at minimum"
  type        = string
}

variable "instance_types" {
  description = "GPU instance types for the node group, in preference order. g5 over p3/p4 here mainly for cost - g5's A10G is plenty for most inference workloads and a lot cheaper than the training-class instances"
  type        = list(string)
  default     = ["g5.xlarge", "g5.2xlarge"]
}

variable "capacity_type" {
  description = "ON_DEMAND or SPOT. SPOT is meaningfully cheaper but nodes can be reclaimed with a 2-minute warning - fine for a fleet behind the autoscaler in this repo since replicas are stateless, riskier if you're not draining connections gracefully"
  type        = string
  default     = "ON_DEMAND"

  validation {
    condition     = contains(["ON_DEMAND", "SPOT"], var.capacity_type)
    error_message = "capacity_type must be ON_DEMAND or SPOT."
  }
}

variable "ami_type" {
  description = "EKS-optimized accelerated AMI - bundles the NVIDIA driver and nvidia-container-runtime so pods don't need to install drivers themselves"
  type        = string
  default     = "AL2_x86_64_GPU"
}

variable "disk_size_gb" {
  description = "Root volume size. Bumped up from the EKS default since container images with CUDA layers run large"
  type        = number
  default     = 200
}

variable "desired_size" {
  type    = number
  default = 1
}

variable "min_size" {
  type    = number
  default = 0
}

variable "max_size" {
  type    = number
  default = 6
}

variable "labels" {
  description = "Kubernetes node labels, so GPU-requiring pods can target this group with a nodeSelector"
  type        = map(string)
  default = {
    "workload-type" = "gpu-inference"
  }
}

variable "taints" {
  description = "Applied to every node in the group so only pods with a matching toleration get scheduled here - keeps general workloads off the expensive GPU nodes"
  type = list(object({
    key    = string
    value  = string
    effect = string
  }))
  default = [
    {
      key    = "nvidia.com/gpu"
      value  = "true"
      effect = "NO_SCHEDULE"
    }
  ]
}

variable "tags" {
  type    = map(string)
  default = {}
}

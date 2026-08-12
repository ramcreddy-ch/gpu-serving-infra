# 04 - infra as code

A single module (`main.tf` / `variables.tf` / `outputs.tf` / `versions.tf`)
that provisions a GPU-backed EKS managed node group - `g5` instances by
default, since the A10G on g5 is generally the better price/performance
pick for inference compared to the training-oriented p3/p4 family, and
managed node groups mean AWS handles the node lifecycle/draining instead of
a hand-rolled ASG + launch template.

This module assumes a cluster, VPC, and subnets already exist - it only
owns the node group itself, not the whole EKS control plane. Splitting it
that way means the node group (which changes relatively often - instance
type experiments, scaling bounds) doesn't force replans of the control
plane and networking (which shouldn't change often at all).

Nodes come up tainted (`nvidia.com/gpu=true:NoSchedule` by default) so only
pods that explicitly tolerate the taint land on the expensive GPU
instances - pair with a `nodeSelector` on `workload-type: gpu-inference`
in the pod spec.

## what running this for real would need

I have not applied this against a real AWS account - there's no cluster
behind it, and standing one up isn't in scope for this repo. To actually
use it you'd need:

- an S3 (or equivalent) backend block in `versions.tf` for remote state,
  which I left out here since it would just point at a bucket that doesn't
  exist
- AWS credentials with EKS/EC2/IAM permissions available to the provider
  (env vars, a profile, or an assumed role - not hardcoded here)
- a `terraform.tfvars` supplying `cluster_name`, `subnet_ids`, and
  `node_role_arn` for a real cluster
- the node IAM role itself already created with
  `AmazonEKSWorkerNodePolicy`, `AmazonEKS_CNI_Policy`, and
  `AmazonEC2ContainerRegistryReadOnly` attached (this module references the
  role by ARN, it doesn't create it - that felt like it belonged with
  whatever module owns cluster-wide IAM, not the node group)

### terraform validate

I don't have the `terraform` CLI installed on the machine I built this on,
so I have not run `terraform validate` or `terraform plan` against this
module. I've hand-checked the HCL for obvious syntax issues (matching
braces, correct block nesting for `scaling_config`/`dynamic "taint"`, valid
references between files) but I'm not going to claim a validate/plan run
that didn't happen. If you have terraform available:

```
cd 04_infra_terraform
terraform init -backend=false
terraform validate
```

`-backend=false` skips backend initialization since none is configured
here.

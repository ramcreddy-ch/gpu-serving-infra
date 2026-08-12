output "node_group_arn" {
  value = aws_eks_node_group.gpu.arn
}

output "node_group_status" {
  value = aws_eks_node_group.gpu.status
}

output "node_group_resources" {
  description = "Underlying autoscaling group info - useful when wiring up cluster-autoscaler's --node-group-auto-discovery tag matching"
  value       = aws_eks_node_group.gpu.resources
}

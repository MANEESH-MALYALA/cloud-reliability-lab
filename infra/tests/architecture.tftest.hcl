mock_provider "aws" {}

variables {
  allowed_client_cidr = "203.0.113.4/32"
  image_uri           = "111111111111.dkr.ecr.ap-south-1.amazonaws.com/reliability-lab@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
}

run "architecture_plan" {
  command = plan

  assert {
    condition     = length(aws_subnet.public) == 2
    error_message = "The architecture must span two availability zones."
  }

  assert {
    condition     = aws_ecs_service.lab.desired_count == 2
    error_message = "Expected two gateway tasks by default."
  }

  assert {
    condition     = aws_lb_target_group.gateway.health_check[0].path == "/readyz"
    error_message = "Route only to ready tasks, not merely alive processes."
  }

  assert {
    condition     = aws_ecs_service.lab.deployment_circuit_breaker[0].rollback
    error_message = "Deployment rollback should be enabled."
  }

  assert {
    condition     = aws_vpc_security_group_ingress_rule.alb_http.cidr_ipv4 == "203.0.113.4/32"
    error_message = "ALB ingress should use the restricted client CIDR."
  }
}

run "reject_public_ingress" {
  command = plan

  variables {
    allowed_client_cidr = "0.0.0.0/0"
  }

  expect_failures = [var.allowed_client_cidr]
}

run "reject_mutable_image" {
  command = plan

  variables {
    image_uri = "example.invalid/lab:latest"
  }

  expect_failures = [var.image_uri]
}

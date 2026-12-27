terraform {
  required_version = ">= 1.10.0"
  backend "s3" {}
}

resource "terraform_data" "example" {
  input = "local remote state verified"
}

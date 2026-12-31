variable "subscription_id" {
  type        = string
  description = "Azure subscription ID"
}

variable "project_name" {
  type    = string
  default = "tayyib"
}

variable "location" {
  type    = string
  default = "denmarkeast"
}

variable "vm_size" {
  type    = string
  default = "Standard_B1s"
}

variable "admin_username" {
  type    = string
  default = "azureuser"
}

variable "ssh_public_key_path" {
  type    = string
  default = "~/.ssh/id_ed25519.pub"
}
